"""Trámites de aseguradora (QRX-021, spec 003 §Trámite de aseguradora).

Lógica pura: la tabla de transiciones, el reparto (enteros, F1–F4), el checklist de pago directo
y el informe médico prellenado. La persistencia (tramites, tramite_historial) va aparte.
Lo que no sale de IDEA.md o de la spec va marcado «no verificado».
"""

from datetime import UTC, datetime, timedelta
from string import Template

from sqlalchemy import func, select, text, update

from app.services import pdf

ESTADOS = (
    "borrador", "documentos_pendientes", "enviado", "en_revision",
    "autorizado", "rechazado", "pagado", "cerrado",
)  # fmt: skip

# Tabla «Transiciones permitidas» de spec 003. Rol: asistente (A) en todas. Sin condiciones aquí:
# las condiciones (422) se evalúan contra los datos del trámite en el servicio.
TRANSICIONES: frozenset[tuple[str, str]] = frozenset(
    {
        ("borrador", "documentos_pendientes"),
        ("documentos_pendientes", "enviado"),
        ("enviado", "en_revision"),
        ("enviado", "documentos_pendientes"),
        ("en_revision", "documentos_pendientes"),
        ("en_revision", "autorizado"),
        ("en_revision", "rechazado"),
        ("autorizado", "en_revision"),
        ("autorizado", "pagado"),
        ("rechazado", "documentos_pendientes"),
        ("rechazado", "cerrado"),
        ("pagado", "cerrado"),
        ("borrador", "cerrado"),
        ("documentos_pendientes", "cerrado"),
    }
)  # fmt: skip

# Checklist de pago directo AXA (IDEA.md §3 y §4 paso 5). Otras modalidades: lista sin verificar.
CHECKLIST = {
    "pago_directo": (
        "informe_medico",
        "solicitud_pago_directo",
        "estudios_con_interpretacion",
    ),
}

PB_MAXIMO = 10000  # 100 % en puntos base


def transicion_permitida(de: str, a: str) -> bool:
    return (de, a) in TRANSICIONES


def checklist(modalidad: str, presentes: set[str]) -> list[str]:
    """Lo que falta del checklist de la modalidad, en el orden de la lista."""
    return [item for item in CHECKLIST.get(modalidad, ()) if item not in presentes]


def _entero(valor: object, nombre: str) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise ValueError(f"{nombre} debe ser un entero ≥ 0")
    return valor


def repartir(
    total: int,
    autorizado: int,
    deducible: int,
    coaseguro: tuple[str, int],
    tope: int | None = None,
) -> dict[str, int]:
    """Reparto de un cargo en centavos (spec 003 §Reparto, R1 a R12).

    `coaseguro` es `("monto", centavos)` o `("pb", puntos_base)`; el porcentaje sale sobre la base
    (autorizado menos deducible) con redondeo de medio centavo hacia arriba y tope opcional.
    """
    total = _entero(total, "total")
    autorizado = _entero(autorizado, "autorizado")
    deducible = _entero(deducible, "deducible")
    modo, valor = coaseguro
    valor = _entero(valor, "coaseguro")
    if not 0 < autorizado <= total:
        raise ValueError("autorizado debe cumplir 0 < autorizado ≤ total del cargo")
    if modo == "pb" and valor > PB_MAXIMO:
        raise ValueError("coaseguro en puntos base fuera de rango")
    deducible_ef = min(deducible, autorizado)
    base = autorizado - deducible_ef
    if modo == "monto":
        monto = valor
        if monto > base:
            raise ValueError("el coaseguro excede la base")
    elif modo == "pb":
        monto = (base * valor + 5000) // 10000
        if tope is not None:
            monto = min(monto, _entero(tope, "tope"))
    else:
        raise ValueError("modo de coaseguro desconocido")
    no_cubierto = total - autorizado
    aseguradora = base - monto
    return {
        "aseguradora": aseguradora,
        "deducible": deducible_ef,
        "coaseguro": monto,
        "no_cubierto": no_cubierto,
        "paciente": deducible_ef + monto + no_cubierto,
    }


# Plantilla del informe médico (antes en app/templates/pdf/). Se rellena con `_rellenar`, que
# escapa cada valor igual que `pdf.render`: un texto del expediente nunca llega como etiqueta.
_PLANTILLA_INFORME = """<html>
<head>
<meta charset="utf-8">
<style>
  @page { size: letter; margin: 1.8cm 1.8cm 2.4cm 1.8cm; }
  body { font-family: Helvetica; font-size: 10.5pt; color: #111111; }
  h1 { font-size: 15pt; margin: 0; }
  .chico { font-size: 9pt; color: #444444; }
  .caja { border: 1px solid #888888; padding: 6px; }
</style>
</head>
<body>
<h1>Informe médico para pago directo</h1>
<div class="chico">Prellenado desde el expediente. Formato y vigencia exigidos por la aseguradora: no verificado.</div>
<br/>
<table width="100%"><tr><td class="caja">
  Paciente: <b>${paciente_nombre}</b><br/>
  Fecha: ${fecha}
</td></tr></table>
<br/>
<table width="100%"><tr><td class="caja">
  Procedimiento: <b>${procedimiento}</b><br/>
  Diagnóstico: ${diagnostico}
</td></tr></table>
<br/><br/><br/>
<table width="100%"><tr>
  <td width="50%">&nbsp;</td>
  <td width="50%" align="center"><br/><br/>______________________________<br/>Firma autógrafa del médico (no verificado: requisitos de firma de la aseguradora)</td>
</tr></table>
</body>
</html>
"""


def _rellenar(plantilla: str, **valores: str) -> str:
    return Template(plantilla).substitute({k: pdf.escapar(v) for k, v in valores.items()})


def informe_html(datos: dict) -> str:
    """Informe médico prellenado desde el expediente."""
    return _rellenar(
        _PLANTILLA_INFORME,
        paciente_nombre=datos["paciente_nombre"],
        procedimiento=pdf.partir_palabras(datos["procedimiento"]),
        diagnostico=pdf.partir_palabras(datos["diagnostico"]),
        fecha=datos["fecha"],
    )


# --- Persistencia: máquina de estados, historial y condiciones (spec 003 E1–E5, E7) -------------

# Transiciones que piden nota (motivo, qué pidió la aseguradora o la razón del reingreso).
REQUIERE_NOTA = {
    ("enviado", "documentos_pendientes"),
    ("en_revision", "documentos_pendientes"),
    ("en_revision", "rechazado"),
    ("autorizado", "en_revision"),
    ("rechazado", "documentos_pendientes"),
    ("borrador", "cerrado"),
    ("documentos_pendientes", "cerrado"),
}


class NoEncontrado(Exception):
    pass


class TransicionInvalida(Exception):
    pass


class Condicion(Exception):
    """422: la transición está en la tabla, pero falta algo; `faltan` dice qué."""

    def __init__(self, faltan: list[str]):
        super().__init__(faltan)
        self.faltan = faltan


class Conflicto(Exception):
    """409: otra transición llegó antes sobre el mismo trámite (E6)."""


def _propio(db, quien, tramite_id):
    from app.models.cobros import Tramite

    t = db.scalar(
        select(Tramite).where(Tramite.consultorio_id == quien.consultorio_id, Tramite.id == tramite_id)
    )  # fmt: skip
    if t is None:
        raise NoEncontrado
    return t


def _historial(db, quien, t, de, a, nota=None, datos=None):
    from app.models.cobros import TramiteHistorial

    db.add(
        TramiteHistorial(
            consultorio_id=quien.consultorio_id, tramite_id=t.id, de=de, a=a, por=quien.id,
            nota=nota, datos=datos or {},
        )
    )  # fmt: skip


def crear(db, quien, paciente_id, caso_id, aseguradora: str, modalidad: str):
    """E1: nace en `borrador`; su primera fila del historial tiene `de = NULL` y quién lo capturó."""
    from app.models.agenda import Caso, Paciente
    from app.models.cobros import Tramite

    paciente = db.scalar(select(Paciente).where(
        Paciente.consultorio_id == quien.consultorio_id, Paciente.id == paciente_id
    ))  # fmt: skip
    caso = db.scalar(select(Caso).where(
        Caso.consultorio_id == quien.consultorio_id, Caso.id == caso_id, Caso.paciente_id == paciente_id
    ))  # fmt: skip
    if paciente is None or caso is None:
        raise NoEncontrado
    t = Tramite(
        consultorio_id=quien.consultorio_id, paciente_id=paciente_id, caso_id=caso_id,
        aseguradora=aseguradora, modalidad=modalidad, estado="borrador", version=1,
    )  # fmt: skip
    db.add(t)
    db.flush()
    _historial(db, quien, t, None, "borrador")
    return t


def _estudios_confirmados(db, quien, paciente_id) -> bool:
    from app.models.expediente import Documento

    return db.scalar(select(Documento.id).where(
        Documento.consultorio_id == quien.consultorio_id, Documento.paciente_id == paciente_id,
        Documento.tipo == "estudio", Documento.estado == "confirmado",
    ).limit(1)) is not None  # fmt: skip


def _poliza(db, quien, t) -> bool:
    from app.models.agenda import Poliza

    return db.scalar(select(Poliza.id).where(
        Poliza.consultorio_id == quien.consultorio_id, Poliza.paciente_id == t.paciente_id,
        Poliza.aseguradora == t.aseguradora,
    ).limit(1)) is not None  # fmt: skip


def _cargo_del_paciente(db, quien, t, cargo_id):
    from app.models.cobros import Cargo

    return db.scalar(select(Cargo).where(
        Cargo.consultorio_id == quien.consultorio_id, Cargo.id == cargo_id,
        Cargo.paciente_id == t.paciente_id,
    ))  # fmt: skip


def _marcas(db, quien, t) -> dict:
    """Las marcas del checklist de la última transición que las capturó (el historial no se edita)."""
    from app.models.cobros import TramiteHistorial

    for h in db.scalars(select(TramiteHistorial).where(
        TramiteHistorial.consultorio_id == quien.consultorio_id, TramiteHistorial.tramite_id == t.id
    ).order_by(TramiteHistorial.en.desc(), TramiteHistorial.id.desc())):  # fmt: skip
        if "checklist" in (h.datos or {}):
            return h.datos["checklist"]
    return {}


def faltantes_checklist(db, quien, t) -> list[str]:
    return self_faltan(t, _marcas(db, quien, t), db, quien)


def _montos(db, quien, t, datos: dict) -> dict:
    """E/F: el reparto se calcula con código a partir de lo que capturó una persona (F8)."""
    from app.services import libro

    cargo_id = datos.get("cargo_id")
    if cargo_id is None or _cargo_del_paciente(db, quien, t, cargo_id) is None:
        raise Condicion(["cargo"])
    lib = libro.consultar(db, quien, t.paciente_id)
    total = sum(libro.importe(x) for x in lib.vigentes(lib.de_cargo(cargo_id)))
    co = datos.get("coaseguro") or {}
    try:
        r = repartir(
            total, datos.get("autorizado_centavos"), (datos.get("deducible_centavos") or 0),
            (co.get("modo"), co.get("valor", 0)), co.get("tope_centavos"),
        )  # fmt: skip
    except (ValueError, TypeError):
        raise Condicion(["montos"]) from None
    return {
        "cargo_id": cargo_id, "autorizado_centavos": datos["autorizado_centavos"],
        "deducible_centavos": (datos.get("deducible_centavos") or 0),
        "coaseguro_modo": co.get("modo"), "coaseguro_pb": co.get("valor") if co.get("modo") == "pb" else None,
        "coaseguro_tope_centavos": co.get("tope_centavos"), "coaseguro_centavos": r["coaseguro"],
        "aseguradora_paga_centavos": r["aseguradora"], "paciente_paga_centavos": r["paciente"],
    }  # fmt: skip


def _condicion(db, quien, t, a: str, nota: str | None, datos: dict):
    """Devuelve (cambios de columnas, datos del historial) o lanza `Condicion` (422)."""
    from app.services import libro

    de = t.estado
    faltan: list[str] = []
    cambios: dict = {}
    hist: dict = {}
    if (de, a) in REQUIERE_NOTA and not (nota or "").strip():
        faltan.append("nota")
    if (de, a) == ("borrador", "documentos_pendientes") and not _poliza(db, quien, t):
        faltan.append("poliza")
    if (de, a) == ("documentos_pendientes", "enviado"):
        marcas = {k: bool((datos.get("checklist") or {}).get(k)) for k in (
            "informe_medico", "solicitud_pago_directo")}  # fmt: skip
        hist["checklist"] = marcas
        faltan += [f"checklist:{x}" for x in self_faltan(t, marcas, db, quien)]
    if (de, a) == ("enviado", "en_revision"):
        if not (datos.get("folio") or "").strip():
            faltan.append("folio")
        cambios["folio"] = (datos.get("folio") or "").strip() or None
    if (de, a) == ("en_revision", "autorizado"):
        cambios.update(_montos(db, quien, t, datos))
        hist["reparto"] = {k: v for k, v in cambios.items() if k.endswith("centavos")}
    if (de, a) == ("autorizado", "pagado"):
        if t.modalidad == "reembolso":
            # Spec 003, fila 9: en reembolso la única condición es una nota.
            if not (nota or "").strip():
                faltan.append("nota")
        else:
            if t.cargo_id is None:
                faltan.append("cargo")
            else:
                lib = libro.consultar(db, quien, t.paciente_id)
                lineas = [
                    x
                    for x in lib.vigentes(lib.de_cargo(t.cargo_id))
                    if x.responsable == "aseguradora"
                ]
                saldos = lib.saldos_de_linea()
                if sum(libro.importe(x) for x in lineas) != t.aseguradora_paga_centavos:
                    faltan.append("reparto_no_aplicado")
                elif sum(saldos.get(x.id, 0) for x in lineas) != 0:
                    faltan.append("saldo_aseguradora")
    if (de, a) == ("autorizado", "en_revision") and t.cargo_id is not None:
        lib = libro.consultar(db, quien, t.paciente_id)
        ids = {x.id for x in lib.vigentes(lib.de_cargo(t.cargo_id))}
        aseg = {p.id for p in lib.vigentes(lib.pagos) if p.pagador == "aseguradora"}
        if any(x.linea_id in ids and x.pago_id in aseg for x in lib.vigentes(lib.aplicaciones)):
            faltan.append("pago_aseguradora_aplicado")
    if faltan:
        raise Condicion(faltan)
    return cambios, hist


def self_faltan(t, marcas: dict, db, quien) -> list[str]:
    presentes = {k for k, v in marcas.items() if v}
    if _estudios_confirmados(db, quien, t.paciente_id):
        presentes.add("estudios_con_interpretacion")
    return checklist(t.modalidad, presentes)


def transicionar(db, quien, tramite_id, a: str, nota: str | None, datos: dict):
    """E2, E3, E5, E6 y E7: cambia el estado con un UPDATE condicionado a estado y versión."""

    from app.models.cobros import Tramite
    from app.services import bitacora

    t = _propio(db, quien, tramite_id)
    de, version = t.estado, t.version
    if not transicion_permitida(de, a):
        raise TransicionInvalida
    cambios, hist = _condicion(db, quien, t, a, nota, datos)
    filas = db.execute(
        update(Tramite)
        .where(Tramite.id == t.id, Tramite.estado == de, Tramite.version == version)
        .values(estado=a, version=version + 1, estado_desde=func.now(), **cambios)
    ).rowcount  # fmt: skip
    if filas != 1:
        raise Conflicto
    _historial(db, quien, t, de, a, nota=(nota or None), datos=hist)
    db.flush()
    db.refresh(t)
    bitacora.registrar(db, quien, "tramite_transicion", "tramite", t.id)
    return t


def informe_pdf(db, quien, tramite_id) -> bytes:
    """Informe médico de un trámite, prellenado desde el expediente (datos sin confirmar: marcados)."""
    from datetime import date

    from app.models.agenda import Caso, Paciente
    from app.models.expediente import Consulta
    from app.services import bitacora

    t = _propio(db, quien, tramite_id)
    paciente = db.get(Paciente, t.paciente_id)
    caso = db.get(Caso, t.caso_id)
    consulta = db.scalar(
        select(Consulta)
        .where(
            Consulta.consultorio_id == quien.consultorio_id,
            Consulta.paciente_id == t.paciente_id,
            Consulta.estado == "firmada",
        )
        .order_by(Consulta.firmada_en.desc())
        .limit(1)
    )
    diagnostico = ", ".join(consulta.diagnosticos) if consulta and consulta.diagnosticos else ""
    contenido = pdf.html_a_pdf(
        informe_html(
            {
                "paciente_nombre": paciente.nombre,
                "procedimiento": caso.procedimiento,
                "diagnostico": diagnostico or "sin consulta firmada con diagnóstico",
                "fecha": date.today().isoformat(),
            }
        )
    )
    bitacora.registrar(db, quien, "tramite.informe_descargado", "tramite", t.id)
    return contenido


# --- Alertas por plazo (E8): un pendiente por cada entrada a un estado que pasó su plazo -------

PLAZOS_DIAS = {"documentos_pendientes": 3, "enviado": 2, "en_revision": 5, "autorizado": 30}


def revisar_plazos(db, quien, ahora: datetime | None = None) -> int:
    """Crea un pendiente para la asistente por cada trámite que lleva más de su plazo en un estado.

    La clave del pendiente es `tramite:<id>:<entrada al estado>`, así que una misma entrada
    no genera dos. El texto solo lleva ids, estado y días (nada del paciente).
    """
    from app.models.agenda import Pendiente
    from app.models.cobros import Tramite

    # Candado de transacción por consultorio: dos ejecuciones a la vez no ven el mismo vacío.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"plazos:{quien.consultorio_id}"},
    )
    ahora = ahora or datetime.now(UTC)
    creados = 0
    tramites = db.scalars(select(Tramite).where(
        Tramite.consultorio_id == quien.consultorio_id, Tramite.estado.in_(PLAZOS_DIAS)
    ))  # fmt: skip
    for t in tramites:
        dias = PLAZOS_DIAS[t.estado]
        if ahora < t.estado_desde + timedelta(days=dias):
            continue
        origen = f"tramite:{t.id}:{int(t.estado_desde.timestamp())}"
        existe = db.scalar(select(Pendiente.id).where(
            Pendiente.consultorio_id == quien.consultorio_id, Pendiente.origen == origen
        ).limit(1))  # fmt: skip
        if existe is not None:
            continue
        db.add(
            Pendiente(
                consultorio_id=quien.consultorio_id, paciente_id=t.paciente_id, caso_id=t.caso_id,
                texto=f"Trámite de aseguradora en {t.estado} más de {dias} días",
                origen=origen,
            )
        )  # fmt: skip
        creados += 1
    db.flush()
    return creados
