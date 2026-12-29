"""Trámites de aseguradora (QRX-021, spec 003: E2, E7, F1–F4, checklist de pago directo, informe)."""

import uuid

import pytest
from sqlalchemy import text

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


# --- Rutas con base de datos: estado, historial, permisos y PDF (E1, E2, E3, E4, E5) -----------

from datetime import UTC, datetime

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    insertar,
    motor_app,
)

# ruff: noqa: F811


def _sesion(app_real, correo):
    puerta = cliente_de(app_real)
    assert entrar(puerta, correo).status_code == 200
    return puerta


@pytest.fixture
def asistente(app_real, datos):
    return _sesion(app_real, datos["correo_asistente"])


@pytest.fixture
def medico(app_real, datos):
    return _sesion(app_real, datos["correo_medico"])


@pytest.fixture
def caso(admin, datos):
    with admin.begin() as c:
        return insertar(
            c, "casos", consultorio_id=datos["consultorio"], medico_id=datos["medico"],
            paciente_id=datos["paciente"], procedimiento="Colecistectomía ficticia",
            fecha=datetime(2027, 3, 4, 15, tzinfo=UTC), origen="programada",
        )  # fmt: skip


def _crear(puerta, datos, caso_id):
    return puerta.post(
        "/api/tramites",
        json={
            "paciente_id": str(datos["paciente"]),
            "caso_id": str(caso_id),
            "aseguradora": "AXA",
            "modalidad": "pago_directo",
        },
    )


def _transicionar(puerta, tramite_id, cuerpo):
    return puerta.post(f"/api/tramites/{tramite_id}/transiciones", json=cuerpo)


def test_tramite_nace_en_borrador_con_historial(asistente, datos, caso):
    respuesta = _crear(asistente, datos, caso)
    assert respuesta.status_code == 201, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "borrador"
    assert len(cuerpo["historial"]) == 1
    assert cuerpo["historial"][0]["de"] is None
    assert cuerpo["historial"][0]["a"] == "borrador"


def test_medico_no_mueve_el_tramite(asistente, medico, datos, caso):
    tramite = _crear(asistente, datos, caso).json()
    assert _crear(medico, datos, caso).status_code == 403
    assert _transicionar(medico, tramite["id"], {"a": "documentos_pendientes"}).status_code == 403


def test_transicion_invalida_no_cambia_nada(asistente, datos, caso):
    tramite = _crear(asistente, datos, caso).json()
    respuesta = _transicionar(asistente, tramite["id"], {"a": "autorizado"})
    assert respuesta.status_code == 409
    leido = asistente.get(f"/api/tramites/{tramite['id']}").json()
    assert leido["estado"] == "borrador"
    assert len(leido["historial"]) == 1


def test_transicion_sin_poliza_responde_422_con_lo_que_falta(asistente, datos, caso):
    tramite = _crear(asistente, datos, caso).json()
    respuesta = _transicionar(asistente, tramite["id"], {"a": "documentos_pendientes"})
    assert respuesta.status_code == 422
    assert respuesta.json()["faltan"] == ["poliza"]


def test_checklist_del_endpoint_marca_lo_que_falta(asistente, datos, caso):
    tramite = _crear(asistente, datos, caso).json()
    respuesta = asistente.get(f"/api/tramites/{tramite['id']}/checklist")
    assert respuesta.status_code == 200
    assert respuesta.json()["faltan"] == [
        "informe_medico", "solicitud_pago_directo", "estudios_con_interpretacion",
    ]  # fmt: skip


def test_informe_pdf_sale_con_cabeceras_de_descarga(asistente, datos, caso):
    tramite = _crear(asistente, datos, caso).json()
    respuesta = asistente.get(f"/api/tramites/{tramite['id']}/informe.pdf")
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == "application/pdf"
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert respuesta.headers["cache-control"] == "no-store"
    assert respuesta.headers["content-security-policy"] == "sandbox"
    assert respuesta.content.startswith(b"%PDF")


def test_tramite_detenido_crea_un_pendiente(admin, asistente, datos, caso):
    with admin.begin() as c:
        insertar(
            c, "polizas", consultorio_id=datos["consultorio"], paciente_id=datos["paciente"],
            aseguradora="AXA", numero="POL-FICTICIA-1",
        )  # fmt: skip
    tramite = _crear(asistente, datos, caso).json()
    assert (
        _transicionar(asistente, tramite["id"], {"a": "documentos_pendientes"}).status_code == 200
    )
    # Lleva 4 días en documentos_pendientes (plazo: 3).
    with admin.begin() as c:
        c.execute(
            text("UPDATE tramites SET estado_desde = now() - interval '4 days' WHERE id = :id"),
            {"id": tramite["id"]},
        )  # fmt: skip
    primera = asistente.post("/api/tramites/plazos/revisar")
    assert primera.status_code == 200
    assert primera.json() == {"pendientes_creados": 1}
    # Misma entrada al estado: no se repite el pendiente.
    segunda = asistente.post("/api/tramites/plazos/revisar")
    assert segunda.json() == {"pendientes_creados": 0}
    with admin.connect() as c:
        n = c.execute(
            text("SELECT count(*) FROM pendientes WHERE origen LIKE :o"),
            {"o": f"tramite:{tramite['id']}%"},
        ).scalar_one()
    assert n == 1


def test_lista_de_tramites_del_paciente(asistente, datos, caso):
    tramite = _crear(asistente, datos, caso).json()
    respuesta = asistente.get("/api/tramites", params={"paciente_id": str(datos["paciente"])})
    assert respuesta.status_code == 200
    assert [t["id"] for t in respuesta.json()] == [tramite["id"]]


# --- Pruebas añadidas tras la revisión: reparto por HTTP, checklist, historial, E6, aislamiento,
# PDF con valores largos y concurrencia de alertas. Solo se agregan; las anteriores no cambian.

from concurrent.futures import ThreadPoolExecutor

from app.tests.test_auth import crear_consultorio
from app.tests.test_libro import cargo_ok, linea
from app.tests.test_recetas import _solapes


def _poliza(admin, datos):
    with admin.begin() as c:
        insertar(
            c, "polizas", consultorio_id=datos["consultorio"], paciente_id=datos["paciente"],
            aseguradora="AXA", numero="POL-FICTICIA-1",
        )  # fmt: skip


def _estudio(admin, datos):
    with admin.begin() as c:
        archivo = insertar(
            c, "archivos", consultorio_id=datos["consultorio"], clave_almacen=uuid.uuid4().hex,
            tamano_bytes=10, tipo_detectado="application/pdf", sha256="0" * 64, escaneo="limpio",
        )  # fmt: skip
        insertar(
            c, "documentos", consultorio_id=datos["consultorio"], paciente_id=datos["paciente"],
            archivo_id=archivo, tipo="estudio", direccion="recibido", canal="consultorio",
            estado="confirmado",
        )  # fmt: skip


def _en_documentos(asistente, admin, datos, caso):
    _poliza(admin, datos)
    t = _crear(asistente, datos, caso).json()
    assert _transicionar(asistente, t["id"], {"a": "documentos_pendientes"}).status_code == 200
    return t["id"]


def _en_revision(asistente, admin, datos, caso):
    tid = _en_documentos(asistente, admin, datos, caso)
    _estudio(admin, datos)
    marcas = {"informe_medico": True, "solicitud_pago_directo": True}
    assert _transicionar(asistente, tid, {"a": "enviado", "checklist": marcas}).status_code == 200
    assert (
        _transicionar(asistente, tid, {"a": "en_revision", "folio": "AXA-FOL-1"}).status_code == 200
    )
    return tid


def test_autorizar_guarda_el_reparto_en_el_historial(asistente, admin, datos, caso):
    tid = _en_revision(asistente, admin, datos, caso)
    cargo = cargo_ok(asistente, datos, caso, linea(4500000, responsable="aseguradora"))
    cuerpo = {
        "a": "autorizado", "cargo_id": cargo["id"], "autorizado_centavos": 4500000,
        "deducible_centavos": 1500000, "coaseguro": {"modo": "pb", "valor": 1000},
    }  # fmt: skip
    respuesta = _transicionar(asistente, tid, cuerpo)
    assert respuesta.status_code == 200, respuesta.text
    datos_reparto = respuesta.json()["historial"][-1]["datos"]["reparto"]
    assert datos_reparto["aseguradora_paga_centavos"] == 2700000
    assert datos_reparto["paciente_paga_centavos"] == 1800000


def test_reparto_fuera_de_rango_responde_422(asistente, admin, datos, caso):
    tid = _en_revision(asistente, admin, datos, caso)
    cargo = cargo_ok(asistente, datos, caso, linea(4500000, responsable="aseguradora"))
    cuerpo = {"a": "autorizado", "cargo_id": cargo["id"], "autorizado_centavos": 4600000}
    respuesta = _transicionar(asistente, tid, cuerpo)
    assert respuesta.status_code == 422
    assert respuesta.json()["faltan"] == ["montos"]
    assert asistente.get(f"/api/tramites/{tid}").json()["estado"] == "en_revision"


def test_enviado_exige_checklist_completo(asistente, admin, datos, caso):
    tid = _en_documentos(asistente, admin, datos, caso)
    sin_estudio = {
        "a": "enviado",
        "checklist": {"informe_medico": True, "solicitud_pago_directo": True},
    }
    respuesta = _transicionar(asistente, tid, sin_estudio)
    assert respuesta.status_code == 422
    assert respuesta.json()["faltan"] == ["checklist:estudios_con_interpretacion"]
    _estudio(admin, datos)
    marcas = {"a": "enviado", "checklist": {"informe_medico": True, "solicitud_pago_directo": True}}
    assert _transicionar(asistente, tid, marcas).status_code == 200


def test_historial_guarda_cada_cambio_en_orden(asistente, admin, datos, caso):
    tid = _en_revision(asistente, admin, datos, caso)
    historial = asistente.get(f"/api/tramites/{tid}").json()["historial"]
    pares = [(h["de"], h["a"]) for h in historial]
    assert pares == [
        (None, "borrador"),
        ("borrador", "documentos_pendientes"),
        ("documentos_pendientes", "enviado"),
        ("enviado", "en_revision"),
    ]
    assert historial[2]["datos"]["checklist"] == {
        "informe_medico": True,
        "solicitud_pago_directo": True,
    }


def test_transiciones_simultaneas_aceptan_una(asistente, admin, datos, caso):
    tid = _en_documentos(asistente, admin, datos, caso)
    _estudio(admin, datos)
    cuerpo = {"a": "enviado", "checklist": {"informe_medico": True, "solicitud_pago_directo": True}}
    with ThreadPoolExecutor(max_workers=2) as pool:
        codigos = sorted(
            r.status_code
            for r in pool.map(lambda _: _transicionar(asistente, tid, cuerpo), range(2))
        )
    assert codigos == [200, 409]


def test_otro_consultorio_responde_404(asistente, admin, datos, caso, app_real):
    tid = _en_documentos(asistente, admin, datos, caso)
    otro = crear_consultorio(admin)
    ajena = _sesion(app_real, otro["correo_asistente"])
    assert ajena.get(f"/api/tramites/{tid}").status_code == 404
    assert ajena.get(f"/api/tramites/{tid}/checklist").status_code == 404
    assert ajena.get(f"/api/tramites/{tid}/informe.pdf").status_code == 404
    assert _transicionar(ajena, tid, {"a": "enviado"}).status_code == 404
    lista = ajena.get("/api/tramites", params={"paciente_id": str(datos["paciente"])})
    assert lista.json() == []


def test_informe_con_valores_largos_no_se_encima(asistente, admin, datos, caso):
    largo = "Colecistectomía" + "x" * 180 + " 12.5 mL/kg, dosis"
    with admin.begin() as c:
        c.execute(
            text("UPDATE casos SET procedimiento = :p WHERE id = :c"), {"p": largo, "c": caso}
        )  # fmt: skip
    tid = _en_documentos(asistente, admin, datos, caso)
    respuesta = asistente.get(f"/api/tramites/{tid}/informe.pdf")
    assert respuesta.status_code == 200
    assert _solapes(respuesta.content) == []


def test_alertas_concurrentes_no_duplican_pendientes(asistente, admin, datos, caso):
    tid = _en_documentos(asistente, admin, datos, caso)
    with admin.begin() as c:
        c.execute(
            text("UPDATE tramites SET estado_desde = now() - interval '4 days' WHERE id = :id"),
            {"id": tid},
        )  # fmt: skip
    with ThreadPoolExecutor(max_workers=2) as pool:
        creados = list(
            pool.map(
                lambda _: asistente.post("/api/tramites/plazos/revisar").json()[
                    "pendientes_creados"
                ],
                range(2),
            )
        )
    assert sum(creados) == 1
    with admin.connect() as c:
        n = c.execute(
            text("SELECT count(*) FROM pendientes WHERE origen LIKE :o"), {"o": f"tramite:{tid}%"}
        ).scalar_one()
    assert n == 1


def test_reembolso_pagado_exige_nota(asistente, admin, datos, caso):
    # Spec 003, fila 9: en `reembolso` la transición a `pagado` solo exige una nota.
    _poliza(admin, datos)
    creado = asistente.post(
        "/api/tramites",
        json={
            "paciente_id": str(datos["paciente"]), "caso_id": str(caso),
            "aseguradora": "AXA", "modalidad": "reembolso",
        },
    )  # fmt: skip
    tid = creado.json()["id"]
    assert _transicionar(asistente, tid, {"a": "documentos_pendientes"}).status_code == 200
    _estudio(admin, datos)
    marcas = {"informe_medico": True, "solicitud_pago_directo": True}
    assert _transicionar(asistente, tid, {"a": "enviado", "checklist": marcas}).status_code == 200
    assert (
        _transicionar(asistente, tid, {"a": "en_revision", "folio": "AXA-FOL-2"}).status_code == 200
    )
    cargo = cargo_ok(asistente, datos, caso, linea(4500000, responsable="paciente"))
    autorizar = {
        "a": "autorizado", "cargo_id": cargo["id"], "autorizado_centavos": 4500000,
        "coaseguro": {"modo": "monto", "valor": 0},
    }  # fmt: skip
    assert _transicionar(asistente, tid, autorizar).status_code == 200
    sin_nota = _transicionar(asistente, tid, {"a": "pagado"})
    assert sin_nota.status_code == 422
    assert sin_nota.json()["faltan"] == ["nota"]
    con_nota = _transicionar(asistente, tid, {"a": "pagado", "nota": "Reembolso depositado"})
    assert con_nota.status_code == 200, con_nota.text
    assert con_nota.json()["estado"] == "pagado"
