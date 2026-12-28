"""Trámites de aseguradora (QRX-021, spec 003 §Trámite de aseguradora).

Lógica pura: la tabla de transiciones, el reparto (enteros, F1–F4), el checklist de pago directo
y el informe médico prellenado. La persistencia (tramites, tramite_historial) va aparte.
Lo que no sale de IDEA.md o de la spec va marcado «no verificado».
"""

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


def informe_html(datos: dict) -> str:
    """Informe médico prellenado desde el expediente. Cada valor se escapa (`pdf.render`)."""
    return pdf.render(
        "informe_medico",
        paciente_nombre=datos["paciente_nombre"],
        procedimiento=datos["procedimiento"],
        diagnostico=datos["diagnostico"],
        fecha=datos["fecha"],
    )
