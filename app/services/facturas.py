"""Facturas CFDI: lectura determinista del XML y cotejo contra el cargo (QRX-029, IDEA.md §5-§6).

Reglas que el código aplica (todas "no verificado" contra el SAT: la validación en línea está
fuera de alcance, IDEA.md §9; lo que sigue es solo forma):
- Namespace CFDI 4.0 (`http://www.sat.gob.mx/cfd/4`) y del Timbre (`.../TimbreFiscalDigital`).
- FormaPago (opcional en CFDI 4.0, p. ej. PPD): si falta se lee como None. Dos dígitos; catálogo
  c_FormaPago no revisado.
- UsoCFDI: una letra y dos dígitos. NO VERIFICADO: forma propuesta por el código, no sale de IDEA.md
  ni de la spec; el catálogo c_UsoCFDI no se revisa.
- RFC: la forma `AAA999999AAA` también es propuesta NO VERIFICADA (no sale de IDEA.md ni de la spec).
- Total: decimal con a lo más dos cifras, se convierte a centavos enteros sin flotantes.
- El total del cargo es la suma de sus renglones vigentes por responsable, igual que
  `GET /api/cargos/{id}` (`total_centavos`). Es la cifra con la que se coteja: decisión de QRX-029.
"""

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from xml.parsers import expat

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agenda import Paciente
from app.models.cobros import Factura, PerfilFiscal
from app.models.expediente import Archivo
from app.services import almacenamiento, auth, bitacora, libro

# Valor propuesto, no verificado con el cliente (igual que el límite de la spec 002).
MAXIMO_XML_BYTES = 1024 * 1024

NS_CFDI = "http://www.sat.gob.mx/cfd/4"
NS_TIMBRE = "http://www.sat.gob.mx/TimbreFiscalDigital"
ACCION_ALTA = "factura.registrada"
MOTIVO_INFECTADO = "El archivo no pasó la revisión de seguridad"

_TOTAL = re.compile(r"(0|[1-9]\d{0,11})(\.\d{1,2})?")
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_RFC = re.compile(r"[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}")
_FORMA_PAGO = re.compile(r"\d{2}")  # no verificado: catálogo c_FormaPago no revisado
_USO_CFDI = re.compile(r"[A-Z]\d{2}")
_ELEMENTOS = {
    (NS_CFDI, "Comprobante"): "Comprobante",
    (NS_CFDI, "Receptor"): "Receptor",
    (NS_TIMBRE, "TimbreFiscalDigital"): "Timbre",
}


class CfdiInvalido(Exception):
    """El XML no se puede leer como CFDI. Nunca lleva el contenido del XML."""


class Rechazo(Exception):
    """Una petición que el servicio no atiende; el router la traduce a HTTP."""

    def __init__(self, estado: int, detalle: str) -> None:
        super().__init__(detalle)
        self.estado = estado
        self.detalle = detalle


@dataclass(frozen=True)
class CfdiLeido:
    uuid_fiscal: uuid.UUID
    total_centavos: int
    rfc_receptor: str
    forma_pago: str | None
    uso_cfdi: str


@dataclass
class Alta:
    factura: Factura
    claves: list[str] = field(default_factory=list)
    uso_cfdi: str = ""


def _atributo(atributos: dict[str, str], nombre: str) -> str:
    valor = atributos.get(nombre)
    if valor is None:
        raise CfdiInvalido(f"falta el dato {nombre}")
    return valor


def _total_en_centavos(texto: str) -> int:
    if not _TOTAL.fullmatch(texto):
        raise CfdiInvalido("el total no tiene la forma esperada")
    # Exacto: se corre el punto dos lugares en Decimal, nunca en flotante.
    return int(Decimal(texto).scaleb(2))


def _valida(texto: str, patron: re.Pattern[str], dato: str) -> str:
    if not patron.fullmatch(texto):
        raise CfdiInvalido(f"el dato {dato} no tiene la forma esperada")
    return texto


def _forma_pago(comprobante: dict[str, str]) -> str | None:
    """FormaPago es opcional en CFDI 4.0 (p. ej. PPD): si no viene, no se inventa."""
    texto = comprobante.get("FormaPago")
    return None if texto is None else _valida(texto, _FORMA_PAGO, "FormaPago")


def leer_cfdi(datos: bytes) -> CfdiLeido:
    """Lee UUID, total, RFC receptor, forma de pago y uso CFDI. Sin DTD ni entidades."""
    if len(datos) > MAXIMO_XML_BYTES:
        raise CfdiInvalido("el XML es demasiado grande")

    encontrados: dict[str, dict[str, str]] = {}

    def rechazar_dtd(*_) -> None:
        raise CfdiInvalido("el XML trae DTD o entidades, no se aceptan")

    def inicio(nombre: str, atributos: dict[str, str]) -> None:
        # Con namespace_separator=" " el nombre llega como "namespace local".
        espacio, _, local = nombre.rpartition(" ")
        clave = _ELEMENTOS.get((espacio, local))
        if clave is not None and clave not in encontrados:
            encontrados[clave] = dict(atributos)

    analizador = expat.ParserCreate(namespace_separator=" ")
    analizador.StartDoctypeDeclHandler = rechazar_dtd
    analizador.EntityDeclHandler = rechazar_dtd
    analizador.StartElementHandler = inicio
    analizador.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try:
        analizador.Parse(datos, True)
    except expat.ExpatError:
        raise CfdiInvalido("el XML no está bien formado") from None

    if "Comprobante" not in encontrados:
        raise CfdiInvalido("el documento no es un CFDI 4.0")
    comprobante = encontrados["Comprobante"]
    receptor = encontrados.get("Receptor", {})
    timbre = encontrados.get("Timbre")
    if timbre is None:
        raise CfdiInvalido("falta el timbre fiscal digital")
    folio = _valida(_atributo(timbre, "UUID"), _UUID, "UUID")

    return CfdiLeido(
        uuid_fiscal=uuid.UUID(folio),
        total_centavos=_total_en_centavos(_atributo(comprobante, "Total")),
        rfc_receptor=_valida(_atributo(receptor, "Rfc"), _RFC, "Rfc"),
        forma_pago=_forma_pago(comprobante),
        uso_cfdi=_valida(_atributo(receptor, "UsoCFDI"), _USO_CFDI, "UsoCFDI"),
    )


def cotejar(cfdi: CfdiLeido, total_cargo: int | None, rfc_perfil: str | None) -> list[dict]:
    """Diferencias entre la factura y el cargo o el perfil fiscal. Lista vacía = coincide."""
    diferencias: list[dict] = []
    if total_cargo is not None and cfdi.total_centavos != total_cargo:
        diferencias.append({"campo": "total", "cfdi": cfdi.total_centavos, "cargo": total_cargo})
    if rfc_perfil is not None and cfdi.rfc_receptor != rfc_perfil:
        diferencias.append(
            {"campo": "rfc_receptor", "cfdi": cfdi.rfc_receptor, "perfil": rfc_perfil}
        )
    return diferencias


# --- Servicio: no hace commit; el router lo hace ---------------------------------------------


def total_del_cargo(
    db: Session, quien: auth.UsuarioSesion, cargo_id: uuid.UUID
) -> tuple[uuid.UUID, int]:
    """Paciente del cargo y su total, con la misma suma que `GET /api/cargos/{id}`."""
    cargo, cuenta = libro.cargo_y_libro(db, quien, cargo_id)
    lineas = cuenta.de_cargo(cargo.id)
    return cargo.paciente_id, sum(s["total_centavos"] for s in cuenta.por_responsable(lineas))


def _rfc_del_perfil(db: Session, consultorio_id: uuid.UUID, paciente_id: uuid.UUID) -> str | None:
    rfcs = db.scalars(
        select(PerfilFiscal.rfc).where(
            PerfilFiscal.consultorio_id == consultorio_id, PerfilFiscal.paciente_id == paciente_id
        )
    ).all()
    return rfcs[0] if len(rfcs) == 1 else None


def _archivo(
    db: Session, consultorio_id: uuid.UUID, datos: bytes, tipo: str, escaneo: str | None
) -> Archivo:
    archivo = Archivo(
        id=uuid.uuid4(),
        consultorio_id=consultorio_id,
        clave_almacen=almacenamiento.clave_nueva(),
        tamano_bytes=len(datos),
        tipo_detectado=tipo,
        sha256=hashlib.sha256(datos).hexdigest(),
        escaneo=escaneo or "pendiente",
    )
    db.add(archivo)
    return archivo


def registrar(
    db: Session,
    quien: auth.UsuarioSesion,
    paciente_id: uuid.UUID,
    cargo_id: uuid.UUID | None,
    xml: bytes,
    pdf: bytes | None,
    almacen: almacenamiento.Almacenamiento,
    escaner: almacenamiento.EscanerDeArchivos,
) -> Alta:
    """Guarda el CFDI (y el PDF) del paciente. Si algo falla al guardar, borra lo ya escrito."""
    try:
        cfdi = leer_cfdi(xml)
    except CfdiInvalido as error:
        raise Rechazo(422, str(error)) from None

    paciente = db.scalar(
        select(Paciente.id).where(
            Paciente.id == paciente_id, Paciente.consultorio_id == quien.consultorio_id
        )
    )
    if paciente is None:
        raise Rechazo(404, "no encontrado")
    if cargo_id is not None:
        try:
            paciente_del_cargo, _ = total_del_cargo(db, quien, cargo_id)
        except libro.NoEncontrado:
            raise Rechazo(404, "no encontrado") from None
        if paciente_del_cargo != paciente_id:
            raise Rechazo(422, "el cargo es de otro paciente")

    repetida = db.scalar(
        select(Factura.id).where(
            Factura.consultorio_id == quien.consultorio_id, Factura.uuid_fiscal == cfdi.uuid_fiscal
        )
    )
    if repetida is not None:
        raise Rechazo(409, "esta factura ya está registrada")
    if pdf is not None and almacenamiento.detectar_tipo(pdf[:16]) != "application/pdf":
        raise Rechazo(422, "el PDF no es un PDF")

    # Se escanean ambos antes de escribir nada.
    escaneo_xml = escaner.escanear(xml)
    escaneo_pdf = escaner.escanear(pdf) if pdf is not None else None
    if "infectado" in (escaneo_xml, escaneo_pdf):
        raise Rechazo(422, MOTIVO_INFECTADO)

    claves: list[str] = []
    try:
        archivo_xml = _archivo(db, quien.consultorio_id, xml, "application/xml", escaneo_xml)
        claves.append(archivo_xml.clave_almacen)
        almacen.guardar(archivo_xml.clave_almacen, xml)
        archivo_pdf = None
        if pdf is not None:
            archivo_pdf = _archivo(db, quien.consultorio_id, pdf, "application/pdf", escaneo_pdf)
            claves.append(archivo_pdf.clave_almacen)
            almacen.guardar(archivo_pdf.clave_almacen, pdf)
        db.flush()
        factura = Factura(
            id=uuid.uuid4(),
            consultorio_id=quien.consultorio_id,
            paciente_id=paciente_id,
            cargo_id=cargo_id,
            uuid_fiscal=cfdi.uuid_fiscal,
            total_centavos=cfdi.total_centavos,
            # La columna es NOT NULL: sin FormaPago se guarda "" y la API lo devuelve como null.
            forma_pago=cfdi.forma_pago or "",
            rfc_receptor=cfdi.rfc_receptor,
            xml_archivo_id=archivo_xml.id,
            pdf_archivo_id=archivo_pdf.id if archivo_pdf is not None else None,
        )
        db.add(factura)
        db.flush()
        bitacora.registrar(db, quien, ACCION_ALTA, "factura", factura.id)
    except Exception:
        borrar_archivos(almacen, claves)
        raise
    return Alta(factura=factura, claves=claves, uso_cfdi=cfdi.uso_cfdi)


def borrar_archivos(almacen: almacenamiento.Almacenamiento, claves: list[str]) -> None:
    for clave in claves:
        almacen.borrar(clave)


@dataclass
class Vista:
    factura: Factura
    cargo_total_centavos: int | None
    diferencias: list[dict]


def ver(db: Session, quien: auth.UsuarioSesion, factura: Factura) -> Vista:
    """Cotejo al leer: si se revierte una línea del cargo después de subir la factura, cambia."""
    cargo_total = None
    if factura.cargo_id is not None:
        try:
            _, cargo_total = total_del_cargo(db, quien, factura.cargo_id)
        except libro.NoEncontrado:
            cargo_total = None
    cfdi = CfdiLeido(
        uuid_fiscal=factura.uuid_fiscal, total_centavos=factura.total_centavos,
        rfc_receptor=factura.rfc_receptor, forma_pago=factura.forma_pago or None,
        uso_cfdi="",  # no se guarda: no hay columna (sin migración en este alcance)
    )  # fmt: skip
    rfc_perfil = _rfc_del_perfil(db, quien.consultorio_id, factura.paciente_id)
    return Vista(factura, cargo_total, cotejar(cfdi, cargo_total, rfc_perfil))


def listar(db: Session, quien: auth.UsuarioSesion, paciente_id: uuid.UUID) -> list[Factura]:
    return list(
        db.scalars(
            select(Factura)
            .where(
                Factura.consultorio_id == quien.consultorio_id, Factura.paciente_id == paciente_id
            )
            .order_by(Factura.creada_en.desc(), Factura.id)
        )
    )
