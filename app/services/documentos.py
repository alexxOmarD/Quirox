"""Liga de documentos y expediente del paciente (IDEA.md §4 paso 5; spec 002 U1–U19).

El paciente sube sin cuenta con una liga de un solo paciente y con vencimiento. Cada archivo cae
"por revisar" hasta que la asistente lo confirma. Aquí se decide qué entra (tipo por bytes, tamaño,
límites, consentimiento) y se guardan los metadatos; el archivo vive detrás de `Almacenamiento`.
"""

import hashlib
import json
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import fijar_consultorio
from app.models.acceso import IntentoLogin, LigaDocumentos
from app.models.agenda import Paciente
from app.models.expediente import (
    DOCUMENTO_TIPOS,
    Archivo,
    AvisoPrivacidad,
    Consentimiento,
    Documento,
)
from app.services import almacenamiento, auth, bitacora, tiempo_real
from app.services.almacenamiento import Almacenamiento, EscanerDeArchivos

VIDA_LIGA = timedelta(hours=72)  # propuesta, no verificada con el cliente
# Cada IP, 20 archivos cada 15 minutos; cuenta aparte de la del login (U5, propuesta).
SUBIDAS_TECHO = 20
SUBIDAS_VENTANA = timedelta(minutes=15)
_MARCA = auth.hash_token("subidas-por-liga")
MOTIVO_INFECTADO = "El archivo no pasó la revisión de seguridad"


@dataclass
class Resultado:
    error: int | None = None
    detalle: str = ""
    reintentar_en: int = 0
    token: str = ""
    expira_en: datetime | None = None
    documento: Documento | None = None
    aviso: AvisoPrivacidad | None = None
    extra: dict = field(default_factory=dict)


# --- Generar y mirar la liga -----------------------------------------------------------------


def crear_liga(
    db: Session, quien: auth.UsuarioSesion, paciente_id: uuid.UUID, vida: timedelta = VIDA_LIGA
) -> Resultado:
    paciente = db.scalar(
        select(Paciente.id).where(
            Paciente.id == paciente_id, Paciente.consultorio_id == quien.consultorio_id
        )
    )
    if paciente is None:
        return Resultado(error=404, detalle="paciente no encontrado")
    token = secrets.token_urlsafe(32)  # 256 bits; en la base solo queda su hash
    liga = LigaDocumentos(
        id=uuid.uuid4(),
        consultorio_id=quien.consultorio_id,
        paciente_id=paciente_id,
        creada_por=quien.id,
        token_hash=auth.hash_token(token),
        expira_en=func.now() + vida,
    )
    db.add(liga)
    db.flush()
    bitacora.registrar(db, quien, "liga.creada", "liga_documentos", liga.id)
    db.commit()
    db.refresh(liga)
    return Resultado(token=token, expira_en=liga.expira_en, extra={"id": liga.id})


def _liga_viva(db: Session, token: str):
    """La liga vigente (id, consultorio, paciente) con la sesión ya fijada a su consultorio, o None."""
    fila = db.execute(text("SELECT * FROM auth_liga(:t)"), {"t": auth.hash_token(token)}).first()
    if fila is None:
        return None
    fijar_consultorio(db, fila.consultorio_id)
    return fila


def _aviso_vigente(db: Session, consultorio_id: uuid.UUID) -> AvisoPrivacidad | None:
    return db.scalar(
        select(AvisoPrivacidad)
        .where(AvisoPrivacidad.consultorio_id == consultorio_id)
        .order_by(AvisoPrivacidad.version.desc())
        .limit(1)
    )


def ver_liga(db: Session, token: str) -> Resultado:
    liga = _liga_viva(db, token)
    if liga is None:
        return Resultado(error=410, detalle="esta liga venció o no existe")
    aviso = _aviso_vigente(db, liga.consultorio_id)
    if aviso is None:
        db.rollback()
        return Resultado(error=503, detalle="este consultorio aún no puede recibir archivos")
    resultado = Resultado(aviso=aviso)
    db.rollback()  # solo lectura: suelta la transacción con la sesión fijada
    return resultado


def revocar_liga(db: Session, quien: auth.UsuarioSesion, liga_id: uuid.UUID) -> Resultado:
    """L1/L5: una liga revocada deja de servir de inmediato (`auth_liga` no la devuelve)."""
    revocada = db.scalar(
        select(LigaDocumentos.id)
        .where(
            LigaDocumentos.id == liga_id,
            LigaDocumentos.consultorio_id == quien.consultorio_id,
            LigaDocumentos.revocada_en.is_(None),
        )
        .with_for_update()
    )
    if revocada is None:
        return Resultado(error=404, detalle="liga no encontrada")
    db.execute(
        text(
            "UPDATE ligas_documentos SET revocada_en = now() WHERE id = :i AND consultorio_id = :c"
        ),
        {"i": liga_id, "c": quien.consultorio_id},
    )
    bitacora.registrar(db, quien, "liga.revocada", "liga_documentos", liga_id)
    db.commit()
    return Resultado()


# --- Recibir un archivo ----------------------------------------------------------------------


def _frenar(db: Session, ip: str) -> int:
    auth._turno(db, f"subida-ip:{ip}")
    previos = db.scalars(
        select(IntentoLogin.creado_en)
        .where(
            IntentoLogin.ip == ip,
            IntentoLogin.correo_hash == _MARCA,
            IntentoLogin.creado_en > func.now() - SUBIDAS_VENTANA,
        )
        .order_by(IntentoLogin.creado_en.desc())
        .limit(SUBIDAS_TECHO)
    ).all()
    lleno = len(previos) >= SUBIDAS_TECHO
    if not lleno:
        db.add(IntentoLogin(correo_hash=_MARCA, ip=ip))
    db.commit()
    return auth._segundos_hasta(previos[-1] + SUBIDAS_VENTANA) if lleno else 0


def _decisiones(aviso: AvisoPrivacidad, version: int | None, crudo: str | None) -> dict | None:
    """U2: la versión vigente y las finalidades aceptadas, con `atencion` y ninguna desconocida."""
    if version != aviso.version or crudo is None:
        return None
    try:
        aceptadas = json.loads(crudo)
    except ValueError:
        return None
    conocidas = set(aviso.finalidades)
    if (
        not isinstance(aceptadas, list)
        or not all(isinstance(f, str) for f in aceptadas)
        or "atencion" not in aceptadas
        or not set(aceptadas) <= conocidas
    ):
        return None
    return {f: "aceptada" if f in aceptadas else "negada" for f in aviso.finalidades}


def _guardar_archivo(
    db: Session,
    consultorio_id: uuid.UUID,
    almacen: Almacenamiento,
    escaner: EscanerDeArchivos,
    datos: bytes,
    tipo_detectado: str,
) -> Archivo:
    clave = almacenamiento.clave_nueva()
    almacen.guardar(clave, datos)
    archivo = Archivo(
        id=uuid.uuid4(),
        consultorio_id=consultorio_id,
        clave_almacen=clave,
        tamano_bytes=len(datos),
        tipo_detectado=tipo_detectado,
        sha256=hashlib.sha256(datos).hexdigest(),
        escaneo=escaner.escanear(datos),
    )
    db.add(archivo)
    return archivo


def _registrar_documento(
    db: Session,
    consultorio_id: uuid.UUID,
    almacen: Almacenamiento,
    archivo: Archivo,
    paciente_id: uuid.UUID,
    tipo: str,
    canal: str,
    liga_id: uuid.UUID | None,
) -> Documento:
    documento = Documento(
        id=uuid.uuid4(),
        consultorio_id=consultorio_id,
        paciente_id=paciente_id,
        archivo_id=archivo.id,
        tipo=tipo,
        direccion="recibido",
        canal=canal,
        liga_id=liga_id,
        estado="por revisar",
    )
    if archivo.escaneo == "infectado":
        # U8: se rechaza, se borra el archivo y queda en la bitácora.
        documento.estado = "rechazado"
        documento.motivo_rechazo = MOTIVO_INFECTADO
        almacen.borrar(archivo.clave_almacen)
        archivo.borrado_en = func.now()
    db.add(documento)
    db.flush()
    if archivo.escaneo == "infectado":
        bitacora.registrar(
            db,
            None,
            "documento.infectado",
            "documento",
            documento.id,
            consultorio_id=consultorio_id,
        )
    tiempo_real.publicar(
        db,
        "documento.recibido",
        {"documento_id": str(documento.id), "paciente_id": str(paciente_id)},
    )
    return documento


def _validar_entrada(datos: bytes, tipo: str) -> Resultado | None:
    if not datos:
        return Resultado(error=422, detalle="el archivo está vacío")
    if tipo not in DOCUMENTO_TIPOS:
        return Resultado(error=422, detalle="tipo de documento desconocido")
    if almacenamiento.detectar_tipo(datos[:16]) is None:
        return Resultado(error=415, detalle="solo se aceptan PDF, JPG, PNG o WebP")
    return None


def subir_por_liga(
    db: Session,
    ip: str,
    token: str,
    datos: bytes,
    tipo: str,
    aviso_version: int | None,
    finalidades: str | None,
    almacen: Almacenamiento,
    escaner: EscanerDeArchivos,
) -> Resultado:
    if falta := _frenar(db, ip):
        return Resultado(
            error=429, detalle="demasiadas subidas; espera un poco", reintentar_en=falta
        )
    liga = _liga_viva(db, token)
    if liga is None:
        return Resultado(error=410, detalle="esta liga venció o no existe")
    # Una liga a la vez: el conteo y el consentimiento único dependen de este candado.
    db.execute(
        text("SELECT 1 FROM ligas_documentos WHERE id = :i AND consultorio_id = :c FOR UPDATE"),
        {"i": liga.id, "c": liga.consultorio_id},
    )
    recibidos = db.scalar(
        select(LigaDocumentos.archivos_recibidos).where(
            LigaDocumentos.id == liga.id, LigaDocumentos.consultorio_id == liga.consultorio_id
        )
    )
    if recibidos >= almacenamiento.MAXIMO_POR_LIGA:
        db.rollback()
        return Resultado(error=429, detalle="esta liga ya recibió todos los archivos que admite")

    ya_consintio = db.scalar(
        select(Consentimiento.id).where(
            Consentimiento.liga_id == liga.id, Consentimiento.consultorio_id == liga.consultorio_id
        )
    )
    decisiones = None
    aviso = None
    if ya_consintio is None:
        aviso = _aviso_vigente(db, liga.consultorio_id)
        if aviso is None:
            db.rollback()
            return Resultado(error=503, detalle="este consultorio aún no puede recibir archivos")
        decisiones = _decisiones(aviso, aviso_version, finalidades)
        if decisiones is None:
            db.rollback()
            return Resultado(error=422, detalle="acepta el aviso de privacidad para subir archivos")
    if (malo := _validar_entrada(datos, tipo)) is not None:
        db.rollback()
        return malo

    archivo = None
    try:
        archivo = _guardar_archivo(
            db,
            liga.consultorio_id,
            almacen,
            escaner,
            datos,
            almacenamiento.detectar_tipo(datos[:16]),
        )
        db.flush()
        documento = _registrar_documento(
            db, liga.consultorio_id, almacen, archivo, liga.paciente_id, tipo, "liga", liga.id
        )
        if decisiones is not None:
            db.add(
                Consentimiento(
                    consultorio_id=liga.consultorio_id,
                    tipo="otorgamiento",
                    paciente_id=liga.paciente_id,
                    aviso_id=aviso.id,
                    liga_id=liga.id,
                    decisiones=decisiones,
                    medio="liga",
                )
            )
        db.execute(
            text(
                "UPDATE ligas_documentos SET archivos_recibidos = archivos_recibidos + 1 "
                "WHERE id = :i AND consultorio_id = :c"
            ),
            {"i": liga.id, "c": liga.consultorio_id},
        )
        db.commit()
    except Exception:
        db.rollback()
        if archivo is not None:
            almacen.borrar(archivo.clave_almacen)
        raise
    return Resultado(documento=documento)


def subir_del_consultorio(
    db: Session,
    quien: auth.UsuarioSesion,
    paciente_id: uuid.UUID,
    datos: bytes,
    tipo: str,
    almacen: Almacenamiento,
    escaner: EscanerDeArchivos,
) -> Resultado:
    existe = db.scalar(
        select(Paciente.id).where(
            Paciente.id == paciente_id, Paciente.consultorio_id == quien.consultorio_id
        )
    )
    if existe is None:
        return Resultado(error=404, detalle="paciente no encontrado")
    if (malo := _validar_entrada(datos, tipo)) is not None:
        return malo
    archivo = None
    try:
        archivo = _guardar_archivo(
            db,
            quien.consultorio_id,
            almacen,
            escaner,
            datos,
            almacenamiento.detectar_tipo(datos[:16]),
        )
        db.flush()
        documento = _registrar_documento(
            db, quien.consultorio_id, almacen, archivo, paciente_id, tipo, "consultorio", None
        )
        bitacora.registrar(db, quien, "documento.subido", "documento", documento.id)
        db.commit()
    except Exception:
        db.rollback()
        if archivo is not None:
            almacen.borrar(archivo.clave_almacen)
        raise
    return Resultado(documento=documento)


# --- Revisar, listar y entregar --------------------------------------------------------------


def _documento(db: Session, consultorio_id: uuid.UUID, documento_id: uuid.UUID) -> Documento | None:
    return db.scalar(
        select(Documento)
        .where(Documento.id == documento_id, Documento.consultorio_id == consultorio_id)
        .with_for_update()
    )


def revisar(
    db: Session,
    quien: auth.UsuarioSesion,
    documento_id: uuid.UUID,
    tipo: str | None,
    motivo: str | None,
) -> Resultado:
    """U15: `por revisar` pasa a `confirmado` (con su tipo) o a `rechazado` (con motivo)."""
    documento = _documento(db, quien.consultorio_id, documento_id)
    if documento is None:
        return Resultado(error=404, detalle="no encontrado")
    if documento.estado != "por revisar":
        db.rollback()
        return Resultado(error=409, detalle="este documento ya fue revisado")
    if motivo is None:
        documento.estado, documento.tipo = "confirmado", tipo
    else:
        documento.estado, documento.motivo_rechazo = "rechazado", motivo
    documento.revisado_por = quien.id
    documento.revisado_en = func.now()
    accion = "documento.confirmado" if motivo is None else "documento.rechazado"
    bitacora.registrar(db, quien, accion, "documento", documento.id)
    db.commit()
    db.refresh(documento)
    return Resultado(documento=documento)


def listar(
    db: Session, consultorio_id: uuid.UUID, estado: str | None, paciente_id: uuid.UUID | None
):
    consulta = (
        select(Documento, Paciente.nombre)
        .join(
            Paciente,
            (Paciente.id == Documento.paciente_id)
            & (Paciente.consultorio_id == Documento.consultorio_id),
        )
        .where(Documento.consultorio_id == consultorio_id)
        .order_by(Documento.creado_en.desc(), Documento.id)
        .limit(200)
    )
    if estado is not None:
        consulta = consulta.where(Documento.estado == estado)
    if paciente_id is not None:
        consulta = consulta.where(Documento.paciente_id == paciente_id)
    return db.execute(consulta).all()


def entregable(db: Session, consultorio_id: uuid.UUID, documento_id: uuid.UUID) -> Resultado:
    """U7: sin escaneo `limpio` no hay URL. Otro consultorio o un id ajeno: 404 (U19)."""
    fila = db.execute(
        select(Documento, Archivo)
        .join(
            Archivo,
            (Archivo.id == Documento.archivo_id)
            & (Archivo.consultorio_id == Documento.consultorio_id),
        )
        .where(Documento.id == documento_id, Documento.consultorio_id == consultorio_id)
    ).first()
    if fila is None:
        return Resultado(error=404, detalle="no encontrado")
    documento, archivo = fila
    if archivo.borrado_en is not None or archivo.escaneo != "limpio":
        return Resultado(error=409, detalle="el archivo aún no está disponible")
    return Resultado(documento=documento, extra={"archivo_id": archivo.id})


def abrir_archivo(
    db: Session, quien: auth.UsuarioSesion, archivo_id: uuid.UUID, almacen: Almacenamiento
) -> tuple[Archivo, bytes] | None:
    fila = db.execute(
        select(Archivo, Documento.id)
        .join(
            Documento,
            (Documento.archivo_id == Archivo.id)
            & (Documento.consultorio_id == Archivo.consultorio_id),
        )
        .where(Archivo.id == archivo_id, Archivo.consultorio_id == quien.consultorio_id)
    ).first()
    if fila is None:
        return None
    archivo, documento_id = fila
    if archivo.borrado_en is not None or archivo.escaneo != "limpio":
        return None
    contenido = almacen.abrir(archivo.clave_almacen)
    bitacora.registrar(
        db,
        quien,
        "documento.descargado",
        "documento",
        documento_id,
        datos={"documento_id": documento_id},
    )
    db.commit()
    return archivo, contenido
