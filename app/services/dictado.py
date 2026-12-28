"""Dictado por voz que llena la nota (spec 002, D1 a D10, P4, P5, P8, E11).

La IA solo propone: la propuesta vive en `solicitudes_ia` y entra a la nota únicamente cuando el
médico la acepta o la edita, por la misma ruta que la captura manual (`consultas.guardar`).

Una llamada tiene tres tiempos y la ruta confirma entre ellos, para no mantener abierta una
transacción (ni el candado de la nota, que frenaría el autoguardado) mientras un proveedor tarda:
`preparar` revisa y guarda el audio, `llamar` habla con los proveedores sin tocar la base, y
`concluir` registra lo que pasó.

Ningún dato clínico sale por un log: aquí no se registra nada.
"""

import hashlib
import re
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as TiempoAgotado
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.acceso import Consultorio
from app.models.expediente import Archivo, AudioDictado, Consentimiento, Consulta, SolicitudIA
from app.routers.consultas import NotaGuardar, SignosCaptura
from app.schemas.base import Entrada, Texto
from app.services import almacenamiento, bitacora, consultas, permisos
from app.services.auth import UsuarioSesion
from app.services.proveedores_ia import Proveedores, ProveedorFallo

# Parámetros de la spec 002 §Parámetros: propuestos, sin verificar con el médico piloto.
MAXIMO_AUDIO_BYTES = 10 * 1024 * 1024  # los 120 s los cuida la pantalla: aquí no se pueden medir
TIEMPO_MAXIMO_IA = 20.0  # segundos por proveedor
LLAMADAS_POR_HORA = 30
VERSION_INSTRUCCIONES = "dictado-v1"
SECCIONES = ("signos_vitales", "observaciones", "exploracion", "diagnosticos", "plan")


class IaNoDisponible(Exception):
    """P4: IA apagada o sin consentimiento. No se llama a nadie; queda la captura manual."""


class LimiteExcedido(Exception):
    """P8."""


class AudioNoPermitido(Exception):
    """D10: no es WebM ni MP4."""


class AudioMuyGrande(Exception):
    """D10."""


class NoHayAudio(Exception):
    """El audio no existe en este consultorio (P9), o ya no se puede reintentar."""


class SeccionInvalida(Exception):
    """D7: lo que se acepta o se edita no pasa las validaciones de la nota (N2 a N4)."""

    def __init__(self, detalle: list):
        self.detalle = detalle


# --- La propuesta (D3) --------------------------------------------------------------------------


class PropuestaNota(Entrada):
    """Lo único que el modelo puede devolver. Todo lo demás —`imc`, firma, dinero, medicamentos,
    cualquier campo desconocido— la rechaza completa. Una sección ausente queda vacía (D4)."""

    model_config = ConfigDict(extra="forbid")

    signos_vitales: SignosCaptura = SignosCaptura()
    observaciones: Texto | None = None
    exploracion: Texto | None = None
    diagnosticos: list[Texto] = Field(default_factory=list)
    plan: Texto | None = None

    @field_validator("signos_vitales", mode="before")
    @classmethod
    def _sin_imc(cls, valor: Any) -> Any:
        # `SignosCaptura` ignora el `imc` del cliente (N2); de una IA es una señal de que el
        # modelo se salió del schema: la propuesta se rechaza completa.
        if isinstance(valor, dict) and "imc" in valor:
            raise ValueError("el IMC no es un dato dictado")
        return valor

    @field_validator("observaciones", "exploracion", "plan", mode="before")
    @classmethod
    def _en_blanco_es_vacio(cls, valor: Any) -> Any:
        return None if isinstance(valor, str) and not valor.strip() else valor

    @field_validator("diagnosticos", mode="before")
    @classmethod
    def _lista(cls, valor: Any) -> Any:
        return [] if valor is None else valor


# --- Filtros deterministas (D5, D6) -------------------------------------------------------------


def _normal(texto: str) -> str:
    """Sin acentos, sin mayúsculas y con la puntuación hecha un espacio."""
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return " ".join(re.sub(r"[^\w]+", " ", sin_acentos.casefold()).split())


def _numeros(transcripcion: str) -> set[Decimal]:
    """Los números escritos con cifras. Los dichos con palabras no cuentan: un signo que solo se
    pudo respaldar así se descarta y el médico lo captura a mano (nunca se inventa)."""
    texto = re.sub(r"(?<=\d),(?=\d)", ".", transcripcion)  # «36,5» es 36.5
    return {Decimal(m) for m in re.findall(r"\d+(?:\.\d+)?", texto)}


def filtrar_signos(signos: dict, transcripcion: str) -> tuple[dict, list[dict]]:
    """D5: un signo numérico que no aparece en la transcripción se quita y se avisa."""
    dichos = _numeros(transcripcion)
    conservados: dict = {}
    descartados: list[dict] = []
    for campo, valor in signos.items():
        if valor is None:
            conservados[campo] = None
            continue
        try:
            esta = Decimal(str(valor)) in dichos
        except InvalidOperation:
            esta = False
        conservados[campo] = valor if esta else None
        if not esta:
            descartados.append({"campo": campo, "motivo": "no encontrado en el dictado"})
    return conservados, descartados


def filtrar_diagnosticos(propuestos: list[str], transcripcion: str) -> tuple[list[str], list[str]]:
    """D6, regla literal de la spec: sin acentos ni mayúsculas, palabra por palabra.

    Conserva los números y las siglas («tipo 1» no pasa si se dictó «tipo 2»). NO entiende
    negaciones: «se descarta apendicitis» respalda «apendicitis». Por eso la pantalla muestra
    siempre la transcripción junto a la propuesta (spike QRX-005, recomendación 5).
    """
    dicho = _normal(transcripcion)
    conservados, descartados = [], []
    for diagnostico in propuestos:
        buscado = _normal(diagnostico)
        if buscado and re.search(rf"(?<!\w){re.escape(buscado)}(?!\w)", dicho):
            conservados.append(diagnostico)
        else:
            descartados.append(diagnostico)
    return conservados, descartados


# --- El audio (D10) -----------------------------------------------------------------------------


# Marcas de audio MP4/AAC; una foto HEIC o un video MOV también empiezan con `ftyp`.
_MARCAS_MP4 = (b"M4A ", b"M4B ", b"mp41", b"mp42", b"isom", b"iso2", b"iso5", b"iso6", b"dash")


def detectar_audio(cabeza: bytes) -> str | None:
    """Por los primeros bytes, nunca por el tipo que declara el cliente. Lo que graba el
    navegador: WebM (Chrome, Firefox) o MP4 (Safari, iOS)."""
    if cabeza[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm"
    if cabeza[4:8] == b"ftyp" and cabeza[8:12] in _MARCAS_MP4:
        return "audio/mp4"
    return None


# --- Los tres tiempos ---------------------------------------------------------------------------


@dataclass
class Preparado:
    usuario: UsuarioSesion
    consulta_id: uuid.UUID
    audio_id: uuid.UUID
    audio: bytes
    tipo: str


@dataclass
class Resultado:
    estado_tecnico: str  # ok | invalida | fallo_proveedor
    transcripcion: str | None = None
    propuesta: dict | None = None
    descartado: list[dict] = field(default_factory=list)
    proveedor: str = ""
    modelo: str = ""


@dataclass
class Salida:
    solicitud_id: uuid.UUID
    audio_id: uuid.UUID
    resultado: Resultado


def _borrador_del_autor(db: Session, quien: UsuarioSesion, consulta_id: uuid.UUID) -> Consulta:
    """D2. Sin candado: el autoguardado de la nota no espera a un proveedor."""
    consulta = db.scalar(
        select(Consulta).where(
            Consulta.id == consulta_id, Consulta.consultorio_id == quien.consultorio_id
        )
    )
    if consulta is None:
        raise consultas.NoEncontrada
    if consulta.estado != "borrador":
        raise consultas.YaCerrada
    if not permisos.puede_firmar(quien.rol, quien.id, consulta.medico_id):
        raise consultas.NoEsAutor
    return consulta


def _ia_vigente(db: Session, consultorio_id: uuid.UUID, paciente_id: uuid.UUID) -> bool:
    """P4 y P2b: la IA está habilitada y el último registro de cada finalidad dice «aceptada»."""
    habilitada = db.scalar(
        select(Consultorio.ia_habilitada).where(Consultorio.id == consultorio_id)
    )
    if not habilitada:
        return False
    for finalidad in ("atencion", "ia_terceros"):
        ultimo = db.scalar(
            select(Consentimiento.decisiones[finalidad].astext)
            .where(
                Consentimiento.consultorio_id == consultorio_id,
                Consentimiento.paciente_id == paciente_id,
                Consentimiento.decisiones.has_key(finalidad),
            )
            .order_by(Consentimiento.secuencia.desc())
            .limit(1)
        )
        if ultimo != "aceptada":
            return False
    return True


def _exigir_cupo(db: Session, quien: UsuarioSesion, excepto: uuid.UUID | None = None) -> None:
    """P8: las llamadas de la última hora, de cualquier función, cuentan juntas.

    La propuesta se registra al terminar la llamada; mientras tanto, los audios recién guardados
    y aún sin resultado cuentan como llamadas en curso. El candado por usuario hace que contar y
    guardar el audio sea un solo paso: dictados en paralelo no ven todos el mismo conteo.
    """
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(quien.id), 0))))
    usadas = db.scalar(
        select(func.count())
        .select_from(SolicitudIA)
        .where(
            SolicitudIA.consultorio_id == quien.consultorio_id,
            SolicitudIA.usuario_id == quien.id,
            SolicitudIA.creada_en > func.now() - timedelta(hours=1),
        )
    )
    en_curso = db.scalar(
        select(func.count())
        .select_from(AudioDictado)
        .join(Consulta, Consulta.id == AudioDictado.consulta_id)
        .where(
            AudioDictado.consultorio_id == quien.consultorio_id,
            Consulta.medico_id == quien.id,
            AudioDictado.estado == "pendiente de reintento",
            AudioDictado.creado_en > func.now() - timedelta(seconds=2 * TIEMPO_MAXIMO_IA + 10),
            AudioDictado.id != excepto if excepto else True,
        )
    )
    if (usadas or 0) + (en_curso or 0) >= LLAMADAS_POR_HORA:
        raise LimiteExcedido


def _exigir_condiciones(
    db: Session,
    quien: UsuarioSesion,
    consulta: Consulta,
    proveedores: Proveedores | None,
    excepto: uuid.UUID | None = None,
) -> Proveedores:
    if proveedores is None or not _ia_vigente(db, quien.consultorio_id, consulta.paciente_id):
        raise IaNoDisponible
    _exigir_cupo(db, quien, excepto)
    return proveedores


def preparar(
    db: Session,
    quien: UsuarioSesion,
    consulta_id: uuid.UUID,
    audio: bytes,
    proveedores: Proveedores | None,
    almacen: almacenamiento.Almacenamiento,
) -> Preparado:
    """D1, D2, D10, P4, P8: revisa todo antes de guardar el audio. Sin esto no llama a nadie."""
    consulta = _borrador_del_autor(db, quien, consulta_id)
    if len(audio) > MAXIMO_AUDIO_BYTES:
        raise AudioMuyGrande
    tipo = detectar_audio(audio[:16])
    if tipo is None:
        raise AudioNoPermitido
    _exigir_condiciones(db, quien, consulta, proveedores)

    clave = almacenamiento.clave_nueva()
    almacen.guardar(clave, audio)
    archivo = Archivo(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, clave_almacen=clave,
        tamano_bytes=len(audio), tipo_detectado=tipo, sha256=hashlib.sha256(audio).hexdigest(),
    )  # fmt: skip
    db.add(archivo)
    db.flush()
    registro = AudioDictado(
        id=uuid.uuid4(), consultorio_id=quien.consultorio_id, consulta_id=consulta.id,
        archivo_id=archivo.id, estado="pendiente de reintento",
    )  # fmt: skip
    db.add(registro)
    db.flush()
    return Preparado(quien, consulta.id, registro.id, audio, tipo)


def preparar_reintento(
    db: Session,
    quien: UsuarioSesion,
    audio_id: uuid.UUID,
    proveedores: Proveedores | None,
    almacen: almacenamiento.Almacenamiento,
) -> Preparado:
    """D8: sin volver a grabar. Vuelve a comprobar todo (P4): el consentimiento pudo cambiar."""
    fila = db.execute(
        select(AudioDictado, Archivo)
        .join(Archivo, Archivo.id == AudioDictado.archivo_id)
        .where(
            AudioDictado.id == audio_id,
            AudioDictado.consultorio_id == quien.consultorio_id,
            AudioDictado.estado == "pendiente de reintento",
        )
    ).first()
    if fila is None:
        raise NoHayAudio
    registro, archivo = fila
    consulta = _borrador_del_autor(db, quien, registro.consulta_id)
    _exigir_condiciones(db, quien, consulta, proveedores, registro.id)
    try:
        audio = almacen.abrir(archivo.clave_almacen)
    except (FileNotFoundError, KeyError):
        raise NoHayAudio from None
    return Preparado(quien, consulta.id, registro.id, audio, archivo.tipo_detectado)


def _con_limite(funcion, *args):
    """Un proveedor que no responde a tiempo falla como cualquier otro (D8)."""
    ejecutor = ThreadPoolExecutor(max_workers=1)
    try:
        return ejecutor.submit(funcion, *args).result(timeout=TIEMPO_MAXIMO_IA)
    except TiempoAgotado:
        raise ProveedorFallo("tardó más del tiempo máximo") from None
    finally:
        ejecutor.shutdown(wait=False, cancel_futures=True)


def llamar(preparado: Preparado, proveedores: Proveedores) -> Resultado:
    """Habla con los proveedores sin tocar la base. Al transcriptor solo le llega el audio y su
    tipo, y al estructurador la transcripción: ningún identificador (P5)."""
    transcriptor, estructurador = proveedores.transcriptor, proveedores.estructurador
    try:
        texto = _con_limite(transcriptor.transcribir, preparado.audio, preparado.tipo)
        if not isinstance(texto, str) or not texto.strip():
            raise ProveedorFallo("transcripción vacía")
    except Exception:  # noqa: BLE001  (cualquier falla de un proveedor es captura manual)
        return Resultado(
            "fallo_proveedor", proveedor=transcriptor.nombre, modelo=transcriptor.modelo
        )
    quien = {"proveedor": estructurador.nombre, "modelo": estructurador.modelo}
    try:
        bruto = _con_limite(estructurador.estructurar, texto)
    except Exception:  # noqa: BLE001
        return Resultado("fallo_proveedor", transcripcion=texto, **quien)
    try:
        propuesta = PropuestaNota.model_validate(bruto)
    except ValidationError:
        # Se rechaza completa y no se guarda lo que dijo el modelo (D3).
        return Resultado("invalida", transcripcion=texto, **quien)

    signos, descartados = filtrar_signos(propuesta.signos_vitales.model_dump(mode="json"), texto)
    diagnosticos, quitados = filtrar_diagnosticos(propuesta.diagnosticos, texto)
    if quitados:
        descartados.append({"campo": "diagnosticos", "motivo": "no encontrado en el dictado"})
    final = {
        "signos_vitales": signos,
        "observaciones": propuesta.observaciones,
        "exploracion": propuesta.exploracion,
        "diagnosticos": diagnosticos,
        "plan": propuesta.plan,
    }
    return Resultado("ok", texto, final, descartados, **quien)


def concluir(db: Session, preparado: Preparado, resultado: Resultado) -> Salida:
    """D8, D9, E11: registra la llamada, deja el audio como corresponde y cierra lo anterior."""
    quien = preparado.usuario
    sugerencia = (
        {**resultado.propuesta, "descartado": resultado.descartado} if resultado.propuesta else None
    )
    solicitud = bitacora.registrar_ia(
        db, quien, "dictado_nota", "consulta", preparado.consulta_id,
        sugerencia=sugerencia, proveedor=resultado.proveedor, modelo=resultado.modelo,
        version_instrucciones=VERSION_INSTRUCCIONES, entrada=preparado.audio,
        estado_tecnico=resultado.estado_tecnico, transcripcion=resultado.transcripcion,
    )  # fmt: skip
    # E11: la propuesta nueva deja descartadas las anteriores que nadie resolvió.
    db.execute(
        update(SolicitudIA)
        .where(
            SolicitudIA.consultorio_id == quien.consultorio_id,
            SolicitudIA.recurso_id == preparado.consulta_id,
            SolicitudIA.funcion == "dictado_nota",
            SolicitudIA.resultado.is_(None),
            SolicitudIA.id != solicitud.id,
        )
        .values(
            resultado="descartada", resuelta_en=func.now(), resuelta_por=quien.id,
            cerrada_por_solicitud_id=solicitud.id,
        )
    )  # fmt: skip
    estado = (
        "pendiente de reintento" if resultado.estado_tecnico == "fallo_proveedor" else "procesado"
    )
    db.execute(
        update(AudioDictado).where(AudioDictado.id == preparado.audio_id).values(estado=estado)
    )
    return Salida(solicitud.id, preparado.audio_id, resultado)


# --- D7: aceptar, editar o descartar ------------------------------------------------------------


def _con_contenido(propuesta: dict, seccion: str) -> bool:
    valor = propuesta[seccion]
    if seccion == "signos_vitales":
        return any(v is not None for v in valor.values())
    return bool(valor)


def resolver(
    db: Session,
    quien: UsuarioSesion,
    solicitud_id: uuid.UUID,
    version: int,
    decisiones: dict[str, dict],
) -> tuple[Consulta | None, str]:
    """Copia a la nota solo lo aceptado o editado, con las validaciones de la captura manual
    (N2 a N4) y la versión de la nota (N13). Devuelve la nota guardada (`None` si no se copió
    nada) y el resultado. Una propuesta se resuelve una sola vez."""
    solicitud = db.scalar(
        select(SolicitudIA)
        .where(
            SolicitudIA.id == solicitud_id,
            SolicitudIA.consultorio_id == quien.consultorio_id,
            SolicitudIA.funcion == "dictado_nota",
        )
        .with_for_update()
    )
    if solicitud is None:
        raise consultas.NoEncontrada
    consulta_id = solicitud.recurso_id
    _borrador_del_autor(db, quien, consulta_id)
    propuesta = solicitud.sugerencia
    if solicitud.resultado is not None or solicitud.estado_tecnico != "ok" or propuesta is None:
        raise bitacora.YaResuelta  # cerrada por otra más nueva, o nunca hubo propuesta

    por_campo: dict[str, str] = {}
    cambios: dict[str, Any] = {}
    for seccion in SECCIONES:
        decision = decisiones.get(seccion)
        if decision is None:
            continue
        if decision["accion"] == "descartar":
            por_campo[seccion] = "descartada"
            continue
        if decision["accion"] == "aceptar" and not _con_contenido(propuesta, seccion):
            continue  # no hay nada que copiar: no se borra lo que el médico ya escribió
        if decision["accion"] == "aceptar":
            valor = propuesta[seccion]
            if seccion == "signos_vitales":
                valor = {k: v for k, v in valor.items() if v is not None}
        else:
            valor = decision.get("valor")
        por_campo[seccion] = "aceptada" if decision["accion"] == "aceptar" else "editada"
        cambios[seccion] = valor

    nota = None
    if cambios:
        try:
            validado = NotaGuardar.model_validate({"version": version, **cambios})
        except ValidationError as error:
            detalle = error.errors(include_url=False, include_context=False, include_input=False)
            raise SeccionInvalida(detalle) from None
        enviado = validado.model_dump(exclude_unset=True)
        signos = enviado.get("signos_vitales", {})
        secciones = {s: enviado[s] for s in consultas.SECCIONES if s in enviado}
        nota = consultas.guardar(db, quien, consulta_id, version, signos, secciones)

    valores = set(por_campo.values())
    resultado = (
        "editada" if "editada" in valores else "aceptada" if "aceptada" in valores else "descartada"
    )
    bitacora.resolver_ia(db, quien, solicitud_id, resultado, por_campo)
    return nota, resultado
