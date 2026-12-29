"""Avisos al teléfono (Web Push, QRX-027).

Quien guarda algo no sabe de esto: al confirmarse una transacción con eventos nuevos (`publicar`),
otro hilo los relee bajo RLS, decide a quién avisar y envía. Así una falla o demora del proveedor
no detiene ni deshace lo guardado, y un evento que se revirtió no existe cuando se relee. Si el
proceso muere antes de enviar, el aviso se pierde pero lo guardado sigue en la app.

El texto es fijo: se ve con el teléfono bloqueado, así que nunca lleva nombre, diagnóstico, monto
ni el texto del pendiente.
"""

import base64
import json
import logging
import os
import re
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor, wait
from functools import lru_cache

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import BaseModel
from sqlalchemy import ColumnElement, Engine, delete, event, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SesionApp
from app.models.acceso import Sesion, Usuario
from app.models.agenda import Pendiente
from app.models.avisos import SuscripcionPush
from app.models.sistema import Bitacora, Evento
from app.services.auth import SesionVigente
from app.services.tiempo_real import sesion_corta

logger = logging.getLogger("quirox")
# A nivel INFO httpx escribe la dirección completa, y con ella se le puede escribir al aparato.
logging.getLogger("httpx").setLevel(logging.WARNING)

# La dirección la manda el navegador: sin esta lista, el servidor llamaría a donde le digan.
# Apple y Microsoft reparten subdominios; Google y Mozilla usan uno fijo.
_DIRECCION = re.compile(
    r"https://(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com"
    r"|(?:[a-z0-9-]+\.)+push\.apple\.com|(?:[a-z0-9-]+\.)+notify\.windows\.com)"
    r"/[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+"
)
APARATOS_POR_PERSONA = 10
# Por consultorio: con el proveedor caído la cola no crece sin fin, y uno lleno no frena a otros.
EN_ESPERA = 50
VIVE_S = 24 * 3600  # si el teléfono está apagado, el proveedor lo guarda un día
ESPERA_S = 5.0
# Apple rechaza firmas de más de un día y pide no renovarlas más de una vez por hora.
FIRMA_VIVE_S = 12 * 3600
_CURVA = ec.SECP256R1()


class DireccionDesconocida(ValueError):
    """No es de un proveedor de avisos conocido o sus llaves no sirven."""


class DeOtroConsultorio(Exception):
    """Ese navegador sigue ligado a otro consultorio: debe pedir una suscripción nueva."""


class Mensaje(BaseModel):
    titulo: str
    cuerpo: str
    url: str


CIRUGIA = Mensaje(
    titulo="Cirugía nueva",
    cuerpo="Hay pendientes por preparar. Ábrelos en Quirox.",
    url="/#/pendientes",
)
AVISAN = ("cirugia.registrada", "pendiente.creado")
PENDIENTE = Mensaje(
    titulo="Tienes un pendiente nuevo", cuerpo="Ábrelo en Quirox.", url="/#/pendientes"
)


# --- Llaves, cifrado y firma --------------------------------------------------------------------


def _b64(dato: bytes) -> str:
    return base64.urlsafe_b64encode(dato).rstrip(b"=").decode()


def _de_b64(texto: str) -> bytes:
    limpio = texto.rstrip("=")
    return base64.b64decode(limpio + "=" * (-len(limpio) % 4), altchars=b"-_", validate=True)


def _punto(llave: ec.EllipticCurvePublicKey) -> bytes:
    return llave.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


@lru_cache(maxsize=1)
def _llave(texto: str) -> ec.EllipticCurvePrivateKey | None:
    try:
        crudo = _de_b64(texto)
        if len(crudo) != 32:
            raise ValueError
        return ec.derive_private_key(int.from_bytes(crudo, "big"), _CURVA)
    except ValueError:
        logger.error("VAPID_LLAVE_PRIVADA está mal escrita: no se enviarán avisos al teléfono")
        return None


def _privada() -> ec.EllipticCurvePrivateKey | None:
    return _llave(settings.vapid_llave_privada) if settings.vapid_llave_privada else None


def llave_publica() -> str | None:
    """La que usa el navegador para suscribirse. None: este servidor no envía avisos."""
    privada = _privada()
    return _b64(_punto(privada.public_key())) if privada else None


def _derivar(sal: bytes, material: bytes, info: bytes, largo: int) -> bytes:
    return HKDF(hashes.SHA256(), largo, sal, info).derive(material)


def cifrar(
    texto: bytes,
    p256dh: str,
    auth: str,
    *,
    sal: bytes | None = None,
    propia: ec.EllipticCurvePrivateKey | None = None,
) -> bytes:
    """RFC 8291: solo ese navegador puede leerlo. `sal` y `propia` son nuevas cada vez."""
    sal = sal or os.urandom(16)
    propia = propia or ec.generate_private_key(_CURVA)
    destino = ec.EllipticCurvePublicKey.from_encoded_point(_CURVA, _de_b64(p256dh))
    mia = _punto(propia.public_key())
    comun = propia.exchange(ec.ECDH(), destino)
    ikm = _derivar(_de_b64(auth), comun, b"WebPush: info\0" + _punto(destino) + mia, 32)
    llave = _derivar(sal, ikm, b"Content-Encoding: aes128gcm\0", 16)
    nonce = _derivar(sal, ikm, b"Content-Encoding: nonce\0", 12)
    cabecera = sal + (4096).to_bytes(4, "big") + bytes([len(mia)]) + mia
    return cabecera + AESGCM(llave).encrypt(nonce, texto + b"\x02", None)


@lru_cache(maxsize=32)
def _firmar(llave: str, audiencia: str, contacto: str, periodo: int) -> str:
    """VAPID (RFC 8292). Se reutiliza durante medio plazo; `periodo` cambia al terminar."""
    privada = _llave(llave)
    vence = (periodo + 2) * (FIRMA_VIVE_S // 2)
    partes = ({"typ": "JWT", "alg": "ES256"}, {"aud": audiencia, "exp": vence, "sub": contacto})
    cuerpo = ".".join(_b64(json.dumps(p, separators=(",", ":")).encode()) for p in partes)
    r, s = decode_dss_signature(privada.sign(cuerpo.encode(), ec.ECDSA(hashes.SHA256())))
    return f"{cuerpo}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


# --- Suscripciones ------------------------------------------------------------------------------


def guardar(db: Session, sesion: SesionVigente, endpoint: str, p256dh: str, auth: str) -> None:
    """Liga este navegador a esta persona y a esta sesión; si era de otra persona, deja de serlo."""
    try:
        if not _DIRECCION.fullmatch(endpoint) or len(_de_b64(auth)) != 16:
            raise DireccionDesconocida
        ec.EllipticCurvePublicKey.from_encoded_point(_CURVA, _de_b64(p256dh))
    except ValueError:
        raise DireccionDesconocida from None
    quien = sesion.usuario
    # `creada_en` se renueva: el tope de aparatos quita los que llevan más tiempo sin abrirse.
    valores = {
        "creada_en": func.now(),
        "usuario_id": quien.id,
        "sesion_id": sesion.id,
        "p256dh": p256dh,
        "auth": auth,
    }
    db.execute(
        insert(SuscripcionPush)
        .values(consultorio_id=quien.consultorio_id, endpoint=endpoint, **valores)
        .on_conflict_do_nothing(index_elements=["endpoint"])
    )
    propia = db.scalar(
        update(SuscripcionPush)
        .where(
            SuscripcionPush.endpoint == endpoint,
            SuscripcionPush.consultorio_id == quien.consultorio_id,
        )
        .values(**valores)
        .returning(SuscripcionPush.id)
    )
    if propia is None:  # la fila existe, pero RLS no la enseña
        db.rollback()
        raise DeOtroConsultorio
    recientes = (
        select(SuscripcionPush.id)
        .where(
            SuscripcionPush.consultorio_id == quien.consultorio_id,
            SuscripcionPush.usuario_id == quien.id,
            SuscripcionPush.id != propia,
        )
        .order_by(SuscripcionPush.creada_en.desc())
        .offset(APARATOS_POR_PERSONA - 1)
    )
    _borrar_libres(db, SuscripcionPush.id.in_(recientes))
    # A una sesión que terminó su vida ya no se le envía, así que el proveedor nunca avisaría (410).
    terminadas = select(Sesion.id).where(
        Sesion.consultorio_id == quien.consultorio_id, Sesion.expira_en <= func.now()
    )
    _borrar_libres(
        db,
        SuscripcionPush.consultorio_id == quien.consultorio_id,
        SuscripcionPush.sesion_id.in_(terminadas),
    )
    db.commit()


def _borrar_libres(db: Session, *condiciones: ColumnElement[bool]) -> None:
    """Se salta las filas que otra alta tiene tomadas: esperarlas con la propia ya tomada puede
    trabar a las dos. Lo que se salte se borra en la siguiente alta."""
    libres = select(SuscripcionPush.id).where(*condiciones).with_for_update(skip_locked=True)
    db.execute(delete(SuscripcionPush).where(SuscripcionPush.id.in_(libres)))


def borrar(db: Session, sesion: SesionVigente, endpoint: str) -> None:
    db.execute(
        delete(SuscripcionPush).where(
            SuscripcionPush.consultorio_id == sesion.usuario.consultorio_id,
            SuscripcionPush.usuario_id == sesion.usuario.id,
            SuscripcionPush.endpoint == endpoint,
        )
    )
    db.commit()


# --- Envío --------------------------------------------------------------------------------------


def transporte(endpoint: str, cuerpo: bytes, cabeceras: dict[str, str]) -> int:
    """Manda la petición al proveedor y devuelve su código. Las pruebas la reemplazan."""
    # `trust_env`: sin él, un proxy del entorno decidiría a dónde va. El cuerpo no se lee.
    with httpx.stream(
        "POST", endpoint, content=cuerpo, headers=cabeceras,
        timeout=ESPERA_S, follow_redirects=False, trust_env=False,
    ) as respuesta:  # fmt: skip
        return respuesta.status_code


def _enviar(suscripcion: SuscripcionPush, mensaje: Mensaje) -> int:
    if not _DIRECCION.fullmatch(suscripcion.endpoint):
        raise DireccionDesconocida
    origen = "/".join(suscripcion.endpoint.split("/", 3)[:3])
    firma = _firmar(
        settings.vapid_llave_privada,
        origen,
        settings.origen_app,
        int(time.time()) // (FIRMA_VIVE_S // 2),
    )
    cuerpo = cifrar(mensaje.model_dump_json().encode(), suscripcion.p256dh, suscripcion.auth)
    cabeceras = {
        "Authorization": f"vapid t={firma}, k={llave_publica()}",
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(VIVE_S),
        "Urgency": "high",
    }
    return transporte(suscripcion.endpoint, cuerpo, cabeceras)


def _destinos(db: Session, consultorio_id: uuid.UUID, eventos: list[uuid.UUID]) -> dict:
    """Un solo mensaje por persona: el de la cirugía resume los pendientes que trae."""
    destinos: dict[uuid.UUID, Mensaje] = {}
    filas = db.scalars(
        select(Evento).where(Evento.consultorio_id == consultorio_id, Evento.id.in_(eventos))
    ).all()
    if any(e.tipo == "cirugia.registrada" for e in filas):
        asistentes = select(Usuario.id).where(
            Usuario.consultorio_id == consultorio_id, Usuario.rol == "asistente"
        )
        destinos |= dict.fromkeys(db.scalars(asistentes), CIRUGIA)
    pendientes = [uuid.UUID(e.datos["pendiente_id"]) for e in filas if e.tipo == "pendiente.creado"]
    asignados = select(Pendiente.asignado_a).where(
        Pendiente.consultorio_id == consultorio_id,
        Pendiente.id.in_(pendientes),
        Pendiente.asignado_a.is_not(None),
    )
    for persona in db.scalars(asignados):
        destinos.setdefault(persona, PENDIENTE)
    return destinos


def avisar(
    engine: Engine, consultorio_id: uuid.UUID, eventos: list[uuid.UUID], actor: uuid.UUID | None
) -> int:
    """Envía lo que toque por esos eventos, menos a quien los provocó. Devuelve cuántos llegaron."""
    with sesion_corta(engine, consultorio_id) as db:
        destinos = _destinos(db, consultorio_id, eventos)
        destinos.pop(actor, None)
        # Vencida por inactividad sigue recibiendo: el teléfono guardado es el caso normal. Al
        # terminar su vida máxima ya no: hay que volver a entrar.
        # El trigger ya borró las revocadas; esto cubre la que se guardó mientras se revocaba.
        suscripciones = db.scalars(
            select(SuscripcionPush)
            .join(Usuario, Usuario.id == SuscripcionPush.usuario_id)
            .join(Sesion, Sesion.id == SuscripcionPush.sesion_id)
            .where(
                SuscripcionPush.consultorio_id == consultorio_id,
                SuscripcionPush.usuario_id.in_(destinos),
                Usuario.activo,
                Sesion.revocada_en.is_(None),
                Sesion.expira_en > func.now(),
            )
        ).all()
        db.expunge_all()
    # Sin conexión a la base mientras se espera a la red.
    vencidas, llegaron = [], 0
    for suscripcion in suscripciones:
        try:
            codigo = _enviar(suscripcion, destinos[suscripcion.usuario_id])
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as error:
            # Una falla con un aparato no deja sin aviso a los demás.
            logger.warning("no se pudo enviar un aviso: %s", type(error).__name__)
            continue
        if codigo in (404, 410):
            vencidas.append(suscripcion.id)
        elif 200 <= codigo < 300:
            llegaron += 1
        else:
            logger.warning("el proveedor de avisos respondió %d", codigo)
    if vencidas:
        with sesion_corta(engine, consultorio_id) as db:
            db.execute(delete(SuscripcionPush).where(SuscripcionPush.id.in_(vencidas)))
            db.commit()
    return llegaron


_hilos = ThreadPoolExecutor(max_workers=2, thread_name_prefix="avisos")
_en_curso: dict[Future, uuid.UUID] = {}  # y de qué consultorio es


def _al_terminar(futuro: Future) -> None:
    _en_curso.pop(futuro, None)
    if error := futuro.exception():
        # Solo el tipo: el texto de un error de la base puede traer direcciones o llaves.
        logger.warning("no se pudieron preparar los avisos: %s", type(error).__name__)


def esperar_envios() -> None:
    """Solo para pruebas: vuelve cuando no queda nada por enviar."""
    wait(list(_en_curso))


@event.listens_for(SesionApp, "after_flush")
def _anotar(db: Session, _) -> None:
    for fila in db.new:
        if isinstance(fila, Evento) and fila.tipo in AVISAN:
            db.info.setdefault("avisos", []).append(fila.id)
        elif isinstance(fila, Bitacora) and fila.usuario_id:
            db.info["avisos_actor"] = fila.usuario_id


@event.listens_for(SesionApp, "after_commit")
def _al_confirmar(db: Session) -> None:
    if db.in_nested_transaction():
        return  # un SAVEPOINT todavía puede revertirse
    eventos, actor = db.info.pop("avisos", None), db.info.pop("avisos_actor", None)
    consultorio_id = db.info.get("consultorio_id")
    if not eventos or consultorio_id is None or _privada() is None:
        return
    if list(_en_curso.values()).count(consultorio_id) >= EN_ESPERA:
        logger.warning("no se enviaron avisos: hay demasiados en espera")
        return
    try:
        futuro = _hilos.submit(avisar, db.get_bind().engine, consultorio_id, eventos, actor)
    except RuntimeError:  # el servidor se está apagando; lo guardado ya quedó
        logger.warning("no se enviaron avisos: el servidor se está apagando")
        return
    _en_curso[futuro] = consultorio_id
    futuro.add_done_callback(_al_terminar)


@event.listens_for(SesionApp, "after_rollback")
def _al_revertir(db: Session) -> None:
    if not db.in_nested_transaction():
        db.info.pop("avisos", None)
        db.info.pop("avisos_actor", None)
