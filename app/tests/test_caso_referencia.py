"""Caso de referencia de punta a punta (QRX-025, IDEA.md §3, §4 y §8).

Colecistectomía laparoscópica de una paciente ficticia asegurada en AXA, con pago directo.
Dos navegadores: celular (paciente y médico) y computadora (asistente). Todo es ficticio.
Corre contra un servidor propio en `UAK_PORT` y una base de pruebas (`*_test`). Ver docs/runbook.md.
"""

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from e2e import caso as harness
from e2e.caso import correr_caso_axa, ruta_historial_registrada


@pytest.fixture(scope="module")
def caso() -> dict:
    """Una sola corrida para las tres pruebas: crea el consultorio ficticio y recorre los pasos."""
    if not (RAIZ / "web" / "dist" / "index.html").exists():
        pytest.skip("falta web/dist: npm --prefix web ci && npm --prefix web run build")
    try:
        return correr_caso_axa()
    except harness.NavegadorNoDisponible as error:
        pytest.skip(str(error))


def test_caso_axa_recorre_los_seis_pasos(caso):
    assert sorted({p["paso"] for p in caso["pasos"]}) == [1, 2, 3, 4, 5, 6]
    obs = caso["obs"]
    assert obs["cita_visible_en_celular_medico"] is True
    assert obs["consulta_en_ficha_asistente"] is True
    assert obs["receta_pdf_bytes"] > 0
    assert obs["pendientes_axa_en_asistente"] >= 1
    assert obs["documentos_recibidos"] == 3


def test_tarjeta_de_solicitud_aparece_en_la_bandeja_al_instante(caso):
    obs = caso["obs"]
    assert obs["tarjeta_en_bandeja_computadora"] is True
    assert obs["sin_recargar"] is True
    assert obs["segundos_hasta_tarjeta"] <= 5


def test_saldo_final_es_cero_y_el_corte_cuadra(caso):
    assert caso["obs"]["saldo_final_centavos"] == 0
    assert caso["obs"]["corte_cuadra"] is True


@pytest.mark.skipif(
    not ruta_historial_registrada(),
    reason="QRX-024 (historial PDF) aún no está en esta rama: GET .../historial.pdf no existe",
)
def test_paso_6_descarga_el_historial_pdf(caso):
    assert caso["obs"]["historial_pdf"] == "%PDF-"
