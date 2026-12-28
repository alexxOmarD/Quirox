"""Trámites de aseguradora (QRX-021, spec 003: E2, E7, F1–F4, checklist de pago directo, informe)."""

import pytest

from app.services import tramites

# Transiciones inválidas de la tabla «Transiciones inválidas» de spec 003.
INVALIDAS = [
    ("borrador", "enviado"),
    ("borrador", "autorizado"),
    ("documentos_pendientes", "autorizado"),
    ("enviado", "autorizado"),
    ("enviado", "pagado"),
    ("en_revision", "pagado"),
]
ESTADOS = [
    "borrador", "documentos_pendientes", "enviado", "en_revision",
    "autorizado", "rechazado", "pagado", "cerrado",
]  # fmt: skip


def test_transicion_invalida_se_rechaza():
    # La tabla de la spec sí permite estas dos; el stub no permite ninguna.
    assert tramites.transicion_permitida("borrador", "documentos_pendientes")
    assert tramites.transicion_permitida("en_revision", "autorizado")
    for de, a in INVALIDAS:
        assert not tramites.transicion_permitida(de, a), (de, a)
    # E7: cerrado es terminal.
    for a in ESTADOS:
        assert not tramites.transicion_permitida("cerrado", a), a


def test_checklist_axa_marca_documentos_faltantes():
    # Pago directo AXA: informe médico, solicitud de pago directo y estudios con interpretación.
    assert tramites.checklist("pago_directo", {"informe_medico"}) == [
        "solicitud_pago_directo",
        "estudios_con_interpretacion",
    ]
    completos = {"informe_medico", "solicitud_pago_directo", "estudios_con_interpretacion"}
    assert tramites.checklist("pago_directo", completos) == []


# Casos R1 a R9 de spec 003 §Reparto: (T, A, D, coaseguro, tope,
#   aseguradora_paga, no_cubierto, paciente_paga, D_ef, coaseguro_centavos).
CASOS_VALIDOS = [
    (4500000, 4500000, 1500000, ("pb", 1000), None, 2700000, 0, 1800000, 1500000, 300000),
    (3333333, 3333333, 1000001, ("pb", 1000), None, 2099999, 0, 1233334, 1000001, 233333),
    (2000005, 2000005, 0, ("pb", 1000), None, 1800004, 0, 200001, 0, 200001),
    (10000000, 10000000, 2000000, ("pb", 1000), 500000, 7500000, 0, 2500000, 2000000, 500000),
    (4500000, 4000000, 1500000, ("monto", 250000), None, 2250000, 500000, 2250000, 1500000, 250000),
    (1200000, 1000000, 1500000, ("pb", 1000), None, 0, 200000, 1200000, 1000000, 0),
    (4500000, 4500000, 0, ("monto", 0), None, 4500000, 0, 0, 0, 0),
    (1234567, 1234567, 234568, ("pb", 2000), None, 799999, 0, 434568, 234568, 200000),
    (2000004, 2000004, 0, ("pb", 1000), None, 1800004, 0, 200000, 0, 200000),
]
CASOS_INVALIDOS = [
    (4500000, 4600000, 0, ("monto", 0)),  # R10: autorizado > total
    (4500000, 4500000, 1500000, ("monto", 3000001)),  # R11: coaseguro > base
    (4500000, 0, 0, ("monto", 0)),  # R12: autorizado = 0
]


@pytest.mark.parametrize(
    "total, autorizado, deducible, coaseguro, tope, asegurado, no_cubierto, paciente, d_ef, coa",
    CASOS_VALIDOS,
)
def test_reparto_separa_aseguradora_y_paciente(
    total, autorizado, deducible, coaseguro, tope, asegurado, no_cubierto, paciente, d_ef, coa
):
    r = tramites.repartir(total, autorizado, deducible, coaseguro, tope)
    assert r["aseguradora"] == asegurado
    assert r["no_cubierto"] == no_cubierto
    assert r["paciente"] == paciente
    assert r["deducible"] == d_ef
    assert r["coaseguro"] == coa
    # F2: la suma es el total del cargo.
    assert r["aseguradora"] + r["paciente"] == total


@pytest.mark.parametrize("total, autorizado, deducible, coaseguro", CASOS_INVALIDOS)
def test_reparto_rechaza_montos_fuera_de_rango(total, autorizado, deducible, coaseguro):
    with pytest.raises(ValueError):
        tramites.repartir(total, autorizado, deducible, coaseguro, None)


def test_informe_medico_se_prellena_del_expediente():
    html = tramites.informe_html(
        {
            "paciente_nombre": "Ana <b>Ficticia</b>",
            "procedimiento": "Colecistectomía laparoscópica",
            "diagnostico": "Colelitiasis sintomática",
            "fecha": "2026-12-20",
        }
    )
    assert "Colelitiasis sintomática" in html
    assert "Colecistectomía laparoscópica" in html
    # Un texto del paciente nunca llega como etiqueta.
    assert "&lt;b&gt;Ficticia&lt;/b&gt;" in html
    assert "<b>Ficticia</b>" not in html
    # Lo que no sale de IDEA.md o la spec se marca como no verificado.
    assert "no verificado" in html
