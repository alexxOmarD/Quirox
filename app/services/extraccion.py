"""Extracción de datos de la constancia fiscal y la póliza (QRX-020; spec 002 E1–E11).

Lo que sale de aquí es una propuesta: nada se guarda hasta que la asistente la acepta (E5).
"""

import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.agenda import Poliza
from app.models.cobros import PerfilFiscal
from app.models.expediente import Archivo, Documento, SolicitudIA
from app.schemas.agenda import PolizaCrear
from app.schemas.cobros import PerfilFiscalCrear
from app.services import almacenamiento, bitacora, dictado, permisos
from app.services.auth import UsuarioSesion
from app.services.proveedores_ia import ProveedorFallo

# Formato del RFC: persona moral (3 letras) o física (4), fecha AAMMDD, homoclave de 3.
# Tomado de la estructura pública del RFC; la regla exacta del SAT no se verificó aquí.
_RFC = re.compile(r"[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{2}[0-9A]")


def _normal(valor: str) -> str:
    """Mayúsculas y sin espacios ni guiones. La Ñ se conserva: el RFC la admite."""
    return re.sub(r"[\s-]", "", valor).upper()


def limpiar_rfc(valor: Any) -> str | None:
    """El RFC normalizado si cumple el formato; `None` para captura manual (E4)."""
    if not isinstance(valor, str):
        return None
    candidato = _normal(valor)
    if _RFC.fullmatch(candidato) is None:
        return None
    return candidato


# Parte del catálogo c_RegimenFiscal del SAT que usa el spike (spikes/documentos). El catálogo
# completo no se verificó aquí: [no verificado] hasta cotejarlo con el SAT.
REGIMENES = {
    "601": "General de Ley Personas Morales",
    "603": "Personas Morales con Fines no Lucrativos",
    "605": "Sueldos y Salarios e Ingresos Asimilados a Salarios",
    "606": "Arrendamiento",
    "612": "Personas Físicas con Actividades Empresariales y Profesionales",
    "616": "Sin obligaciones fiscales",
    "621": "Incorporación Fiscal",
    "626": "Régimen Simplificado de Confianza",
}


def _clave_regimen(nombre: str) -> str | None:
    buscado = _normal_texto(nombre)
    for clave, oficial in REGIMENES.items():
        if buscado == _normal_texto(oficial):
            return clave
    return None


def _normal_texto(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sin_acentos.upper().split())


def _campo(texto: str, etiqueta: str) -> str | None:
    """Valor de una línea «Etiqueta: valor». Si la etiqueta aparece varias veces, da la primera."""
    encontrado = re.search(rf"^\s*{etiqueta}\s*:\s*(.+?)\s*$", texto, re.MULTILINE | re.IGNORECASE)
    return encontrado.group(1) if encontrado else None


def extraer_constancia_de_texto(texto: str) -> dict[str, Any]:
    """Campos de la constancia leídos del texto del PDF (E1, primero el parser; E4 en cada campo)."""
    regimenes = []
    for nombre in re.findall(
        r"^\s*R[ée]gimen Fiscal\s*:\s*(.+?)\s*$", texto, re.MULTILINE | re.IGNORECASE
    ):
        clave = _clave_regimen(nombre)
        if clave and clave not in regimenes:
            regimenes.append(clave)
    cp = _campo(texto, r"C[óo]digo Postal")
    return {
        "rfc": limpiar_rfc(_campo(texto, "RFC")),
        "razon_social": _campo(texto, r"Nombre, denominaci[óo]n o raz[óo]n social"),
        "regimenes": regimenes,
        "cp": cp if cp and re.fullmatch(r"\d{5}", cp) else None,
    }


# --- Lectores y modelos de visión (detrás de interfaces, con Fakes; ADR 0005) ----------------------


class LectorDeTexto(Protocol):
    """Texto del PDF. Sin lector real: `SinLector` (la captura manual cubre el hueco, E8)."""

    def leer(self, archivo: bytes) -> str | None: ...


class SinLector:
    def leer(self, archivo: bytes) -> str | None:
        return None


class LectorFake:
    """Lee el archivo como texto UTF-8, sin PDF. Solo para pruebas."""

    def leer(self, archivo: bytes) -> str | None:
        return archivo.decode("utf-8")


class ModeloDeVision(Protocol):
    nombre: str
    modelo: str

    def extraer(self, imagen: bytes, tipo: str) -> Any:
        """Imagen → objeto JSON que se valida contra el schema de la propuesta (E3)."""
        ...


class SinVision:
    nombre = "ninguno"
    modelo = "ninguno"

    def extraer(self, imagen: bytes, tipo: str) -> Any:
        raise ProveedorFallo("no hay modelo de visión configurado")


@dataclass
class VisionFake:
    """Devuelve `salida` tal cual; anota cada llamada y puede fallar a propósito."""

    salida: Any = field(default_factory=dict)
    falla: bool = False
    nombre: str = "fake"
    modelo: str = "fake-vision"
    llamadas: list[tuple[bytes, str]] = field(default_factory=list)

    def extraer(self, imagen: bytes, tipo: str) -> Any:
        self.llamadas.append((imagen, tipo))
        if self.falla:
            raise ProveedorFallo("visión de mentira caída")
        return self.salida


# --- Schemas de propuesta (E2, E3): campos extra prohibidos, todo opcional, longitudes máximas ---


class PropuestaFiscal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rfc: str | None = Field(default=None, max_length=13)
    razon_social: str | None = Field(default=None, max_length=200)
    regimen: str | None = Field(default=None, max_length=10)
    cp: str | None = Field(default=None, max_length=5)


class PropuestaPoliza(BaseModel):
    model_config = ConfigDict(extra="forbid")
    aseguradora: str | None = Field(default=None, max_length=120)
    numero_poliza: str | None = Field(default=None, max_length=60)


def _poliza_de_texto(texto: str) -> dict[str, str | None]:
    return {
        "aseguradora": _campo(texto, r"Aseguradora"),
        "numero_poliza": _campo(texto, r"N[úu]mero de p[óo]liza"),
    }


@dataclass
class Propuesta:
    estado: Literal["ok", "invalida", "fallo_proveedor"]
    campos: dict[str, Any] = field(default_factory=dict)
    descartados: list[str] = field(default_factory=list)
    proveedor: str = "ninguno"
    modelo: str = "ninguno"


def _fusionar(del_texto: dict[str, Any], del_modelo: dict[str, Any]) -> dict[str, Any]:
    """Lo leído del texto tiene prioridad; el modelo solo llena huecos (spike, reglas)."""
    final = {}
    for clave in set(del_texto) | set(del_modelo):
        final[clave] = del_texto.get(clave) or del_modelo.get(clave)
    return final


def proponer_fiscal(
    texto: str | None, imagen: bytes | None, vision: ModeloDeVision | None
) -> Propuesta:
    """Constancia: parser primero (E1). El modelo de visión solo si el parser deja campos vacíos
    y hay vía libre (`vision` no es None). Cada campo pasa por E4 antes de salir."""
    del_texto = extraer_constancia_de_texto(texto) if texto else {}
    campos = {
        "rfc": del_texto.get("rfc"),
        "razon_social": del_texto.get("razon_social"),
        "regimen": None,
        "cp": del_texto.get("cp"),
    }
    regimenes = del_texto.get("regimenes", [])
    if len(regimenes) == 1:
        campos["regimen"] = regimenes[0]
    proveedor, modelo = "ninguno", "ninguno"
    if any(v is None for v in campos.values()) and vision is not None and imagen is not None:
        proveedor, modelo = vision.nombre, vision.modelo
        try:
            bruto = vision.extraer(imagen, "constancia_fiscal")
        except Exception:  # noqa: BLE001  (cualquier falla de un proveedor es captura manual)
            return Propuesta("fallo_proveedor", campos, [], proveedor, modelo)
        try:
            del_modelo = PropuestaFiscal.model_validate(bruto).model_dump()
        except ValidationError:
            return Propuesta("invalida", {}, [], proveedor, modelo)  # E3: todo se rechaza
        campos = _fusionar(campos, del_modelo)
    return Propuesta("ok", _filtrar_fiscal(campos), [], proveedor, modelo)


def _filtrar_fiscal(campos: dict[str, Any]) -> dict[str, Any]:
    """E4: un campo que no cumple se vacía para captura manual; no se adivina."""
    final = dict(campos)
    final["rfc"] = limpiar_rfc(campos.get("rfc"))
    if not (isinstance(campos.get("cp"), str) and re.fullmatch(r"\d{5}", campos["cp"])):
        final["cp"] = None
    if campos.get("regimen") not in REGIMENES:
        final["regimen"] = None
    return final


def proponer_poliza(
    texto: str | None, imagen: bytes | None, vision: ModeloDeVision | None
) -> Propuesta:
    del_texto = _poliza_de_texto(texto) if texto else {}
    campos: dict[str, Any] = {
        "aseguradora": del_texto.get("aseguradora"),
        "numero_poliza": del_texto.get("numero_poliza"),
    }
    proveedor, modelo = "ninguno", "ninguno"
    if any(v is None for v in campos.values()) and vision is not None and imagen is not None:
        proveedor, modelo = vision.nombre, vision.modelo
        try:
            bruto = vision.extraer(imagen, "poliza")
        except Exception:  # noqa: BLE001
            return Propuesta("fallo_proveedor", campos, [], proveedor, modelo)
        try:
            del_modelo = PropuestaPoliza.model_validate(bruto).model_dump()
        except ValidationError:
            return Propuesta("invalida", {}, [], proveedor, modelo)
        campos = _fusionar(campos, del_modelo)
    return Propuesta("ok", campos, [], proveedor, modelo)


# --- Persistencia: la propuesta queda en la bitácora de IA; nada más se escribe hasta aceptar ----

VERSION_INSTRUCCIONES = "extraccion-v1"
TIPOS = {"constancia_fiscal": "factura", "poliza": "paciente"}  # recurso que se edita (E10)


class Error(Exception):
    def __init__(self, codigo: int, detalle: str) -> None:
        super().__init__(detalle)
        self.codigo = codigo
        self.detalle = detalle


@dataclass
class Extraccion:
    solicitud_id: uuid.UUID
    propuesta: dict[str, Any]


def _documento(db: Session, quien: UsuarioSesion, documento_id: uuid.UUID) -> Documento:
    documento = db.scalar(
        select(Documento).where(
            Documento.id == documento_id, Documento.consultorio_id == quien.consultorio_id
        )
    )
    if documento is None:
        raise Error(404, "no existe el documento")
    if documento.tipo not in TIPOS:
        raise Error(409, "este documento no se extrae con IA")
    return documento


def extraer(
    db: Session,
    quien: UsuarioSesion,
    documento_id: uuid.UUID,
    almacen: almacenamiento.Almacenamiento,
    lector: LectorDeTexto,
    vision: ModeloDeVision | None,
) -> Extraccion:
    documento = _documento(db, quien, documento_id)
    if not permisos.puede(quien.rol, TIPOS[documento.tipo], "editar"):
        raise Error(403, "tu rol no permite esta acción")
    if vision is not None and not dictado._ia_vigente(
        db, quien.consultorio_id, documento.paciente_id
    ):
        vision = None  # sin IA habilitada o sin consentimiento de terceros, no sale nada (P4)
    archivo = db.get(Archivo, documento.archivo_id)
    if archivo is None or archivo.escaneo != "limpio":
        raise Error(409, "el archivo no está limpio para extraer")
    bytes_ = almacen.abrir(archivo.clave_almacen)
    texto = lector.leer(bytes_)
    if documento.tipo == "constancia_fiscal":
        propuesta = proponer_fiscal(texto, bytes_, vision)
    else:
        propuesta = proponer_poliza(texto, bytes_, vision)
    sugerencia = propuesta.campos if propuesta.estado == "ok" else None
    solicitud = bitacora.registrar_ia(
        db, quien, "extraccion_documento", "documento", documento.id,
        sugerencia=sugerencia, proveedor=propuesta.proveedor, modelo=propuesta.modelo,
        version_instrucciones=VERSION_INSTRUCCIONES, entrada=bytes_,
        estado_tecnico=propuesta.estado,
    )  # fmt: skip
    # E11: la propuesta nueva deja descartadas las anteriores que nadie resolvió.
    db.execute(
        update(SolicitudIA)
        .where(
            SolicitudIA.consultorio_id == quien.consultorio_id,
            SolicitudIA.recurso_id == documento.id,
            SolicitudIA.funcion == "extraccion_documento",
            SolicitudIA.resultado.is_(None),
            SolicitudIA.id != solicitud.id,
        )
        .values(
            resultado="descartada", resuelta_en=func.now(), resuelta_por=quien.id,
            cerrada_por_solicitud_id=solicitud.id,
        )
    )  # fmt: skip
    db.commit()
    return Extraccion(solicitud.id, sugerencia or {})


def resolver(
    db: Session,
    quien: UsuarioSesion,
    solicitud_id: uuid.UUID,
    accion: Literal["aceptar", "descartar"],
    campos: dict[str, Any],
) -> None:
    """E5, E6: solo al aceptar se escribe, y con las mismas validaciones que la captura manual."""
    solicitud = db.scalar(
        select(SolicitudIA).where(
            SolicitudIA.id == solicitud_id,
            SolicitudIA.consultorio_id == quien.consultorio_id,
            SolicitudIA.funcion == "extraccion_documento",
        )
    )
    if solicitud is None:
        raise Error(404, "no existe la propuesta")
    if solicitud.resultado is not None:
        raise Error(409, "la propuesta ya fue resuelta")
    documento = _documento(db, quien, solicitud.recurso_id)
    if not permisos.puede(quien.rol, TIPOS[documento.tipo], "editar"):
        raise Error(403, "tu rol no permite esta acción")
    sugerido = dict(solicitud.sugerencia or {})
    por_campo: dict[str, str] = {}
    if accion == "aceptar":
        enviados = {k: v for k, v in campos.items() if v is not None}
        final = {**sugerido, **enviados}
        for clave, valor in final.items():
            if valor is None:
                continue
            editado = clave in enviados and enviados[clave] != sugerido.get(clave)
            por_campo[clave] = "editada" if editado else "aceptada"
        _escribir(db, quien, documento, final)
        resultado = "editada" if "editada" in por_campo.values() else "aceptada"
    else:
        resultado = "descartada"
    solicitud.resultado = resultado
    solicitud.resultado_por_campo = por_campo or None
    solicitud.resuelta_en = func.now()
    solicitud.resuelta_por = quien.id
    db.commit()


def _escribir(
    db: Session, quien: UsuarioSesion, documento: Documento, datos: dict[str, Any]
) -> None:
    if documento.tipo == "constancia_fiscal":
        try:
            perfil = PerfilFiscalCrear.model_validate(
                {**datos, "paciente_id": documento.paciente_id, "documento_id": documento.id}
            )
        except ValidationError as error:
            raise Error(422, "faltan datos del perfil fiscal o no son válidos") from error
        db.add(PerfilFiscal(consultorio_id=quien.consultorio_id, **perfil.model_dump()))
        return
    try:
        poliza = PolizaCrear.model_validate(
            {"aseguradora": datos.get("aseguradora"), "numero": datos.get("numero_poliza")}
        )
    except ValidationError as error:
        raise Error(422, "faltan datos de la póliza o no son válidos") from error
    db.add(
        Poliza(
            consultorio_id=quien.consultorio_id, paciente_id=documento.paciente_id,
            aseguradora=poliza.aseguradora, numero=poliza.numero, vigencia_fin=poliza.vigencia_fin,
        )
    )  # fmt: skip
