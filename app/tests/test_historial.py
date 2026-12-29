"""Historial clínico en PDF (QRX-024, spec 002 N16): notas firmadas con sus adendas, recetas y cirugías."""

import io
import re
import uuid
from datetime import UTC, datetime

from pypdf import PdfReader
from sqlalchemy import text

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    cambiar,
    cliente_de,
    crear_consultorio,
    datos,
    insertar,
    motor_app,
)
from app.tests.test_ficha import fila, nota, receta
from app.tests.test_libro import _entrar, medico  # noqa: F401

# ruff: noqa: F811


def dia(n: int) -> datetime:
    return datetime(2026, 3, n, 15, tzinfo=UTC)


def historial(cliente, datos, paciente=None):
    return cliente.get(f"/api/pacientes/{paciente or datos['paciente']}/historial.pdf")


def paginas(contenido: bytes) -> list[str]:
    assert contenido.startswith(b"%PDF-"), contenido[:20]
    return [p.extract_text() for p in PdfReader(io.BytesIO(contenido)).pages]


def plano(texto: str) -> str:
    return re.sub(r"\s+", " ", texto)


def firmada(admin, datos, **valores) -> uuid.UUID:
    base = {
        "estado": "firmada", "firmada_en": dia(2), "firmada_por": datos["medico"],
        "huella_sha256": "0" * 64,
    }  # fmt: skip
    return nota(admin, datos, **base | valores)


def adenda(admin, datos, consulta, texto_adenda: str, cuando: datetime) -> uuid.UUID:
    return fila(
        admin, datos, "adendas", consulta_id=consulta, autor_id=datos["medico"],
        texto=texto_adenda, creada_en=cuando,
    )  # fmt: skip


def test_historial_incluye_notas_firmadas_y_adendas(admin, datos, medico):
    consulta = firmada(
        admin, datos, exploracion="ExploracionUnica", plan="PlanUnico", diagnosticos=["DxUnico"]
    )
    adenda(admin, datos, consulta, "AdendaUnica", dia(3))
    receta(admin, datos, consulta)
    fila(
        admin, datos, "casos", paciente_id=datos["paciente"], medico_id=datos["medico"],
        procedimiento="CirugiaUnica", fecha=dia(4), origen="programada", estado="realizado",
    )  # fmt: skip
    with admin.begin() as c:
        c.execute(
            text("UPDATE pacientes SET alergias = ARRAY['AlergiaUnica'] WHERE id = :p"),
            {"p": datos["paciente"]},
        )

    respuesta = historial(medico, datos)

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.content.startswith(b"%PDF-")
    assert respuesta.headers["content-type"] == "application/pdf"
    assert respuesta.headers["content-disposition"].startswith("attachment")
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in respuesta.headers["cache-control"]
    assert "sandbox" in respuesta.headers["content-security-policy"]
    contenido = plano("\n".join(paginas(respuesta.content)))
    for esperado in (
        "Paciente Ficticia", "AlergiaUnica", "ExploracionUnica", "PlanUnico", "DxUnico",
        "AdendaUnica", "Tabletas", "CirugiaUnica",
    ):  # fmt: skip
        assert esperado in contenido, esperado


def test_historial_respeta_orden_cronologico(admin, datos, medico):
    firmada(admin, datos, creada_en=dia(9), plan="NotaTardia")
    temprana = firmada(admin, datos, creada_en=dia(1), plan="NotaTemprana")
    adenda(admin, datos, temprana, "AdendaDeTemprana", dia(3))

    contenido = plano("\n".join(paginas(historial(medico, datos).content)))

    assert contenido.index("NotaTemprana") < contenido.index("AdendaDeTemprana")
    assert contenido.index("AdendaDeTemprana") < contenido.index("NotaTardia")


def test_historial_excluye_borradores_y_descartadas(admin, datos, medico):
    nota(admin, datos, estado="borrador", plan="BorradorSecreto")
    nota(admin, datos, estado="descartada", plan="DescartadaSecreta")
    firmada(admin, datos, plan="FirmadaVisible")

    contenido = plano("\n".join(paginas(historial(medico, datos).content)))

    assert "FirmadaVisible" in contenido
    assert "BorradorSecreto" not in contenido
    assert "DescartadaSecreta" not in contenido


def test_otro_consultorio_no_descarga_el_historial(app_real, admin, datos, medico):
    ajeno = _entrar(app_real, crear_consultorio(admin), "medico")
    ruta = f"/api/pacientes/{datos['paciente']}/historial.pdf"

    assert ajeno.get(ruta).status_code == 404
    assert medico.get(f"/api/pacientes/{uuid.uuid4()}/historial.pdf").status_code == 404
    assert cliente_de(app_real).get(ruta).status_code == 401


def test_la_descarga_queda_en_bitacora_solo_con_ids(admin, datos, medico):
    firmada(admin, datos, plan="ContenidoClinico")
    assert historial(medico, datos).status_code == 200

    with admin.connect() as c:
        filas = c.execute(
            text(
                "SELECT accion, recurso_tipo, recurso_id, datos::text FROM bitacora "
                "WHERE consultorio_id = :c AND accion = 'historial.descargado'"
            ),
            {"c": datos["consultorio"]},
        ).all()

    assert len(filas) == 1, filas
    _accion, tipo, recurso, cuerpo = filas[0]
    assert (tipo, recurso) == ("paciente", datos["paciente"])
    assert "Paciente Ficticia" not in cuerpo and "ContenidoClinico" not in cuerpo


def test_cada_hoja_lleva_paciente_y_folio(admin, datos, medico):
    for i in range(40):
        firmada(admin, datos, plan=f"Plan numero {i} " + "texto clinico " * 20)

    hojas = [plano(p) for p in paginas(historial(medico, datos).content)]

    assert len(hojas) > 1
    for hoja in hojas:
        assert "Paciente Ficticia" in hoja
        assert "Folio" in hoja


def test_valores_largos_no_se_encima_ni_parten_cantidades(admin, datos, medico):
    firmada(admin, datos, plan="x" * 200 + " dosis 12.5 mg/kg cada 8 h")

    contenido = plano("\n".join(paginas(historial(medico, datos).content)))

    assert "12.5 mg/kg" in contenido
    assert "x" * 200 not in contenido
