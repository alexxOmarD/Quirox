"""Nota clínica: captura, IMC, firma y adendas (QRX-015, spec 002 N1 a N15)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models.expediente import Consulta
from app.services import consultas
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    HASH,
    admin,
    app_real,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    insertar,
    motor_app,
    uno,
)

# ruff: noqa: F811

COMPLETA = {
    "observaciones": "Dolor ficticio en hipocondrio derecho",
    "diagnosticos": ["Colecistitis ficticia"],
    "plan": "Colecistectomía",
}


def _entrar(app_real, correo):
    cliente = cliente_de(app_real)
    assert entrar(cliente, correo).status_code == 200
    return cliente


@pytest.fixture
def medico(app_real, datos):
    return _entrar(app_real, datos["correo_medico"])


@pytest.fixture
def asistente(app_real, datos):
    return _entrar(app_real, datos["correo_asistente"])


@pytest.fixture
def colega(admin, app_real, datos):
    """Otro médico del mismo consultorio."""
    correo = f"colega-{uuid.uuid4().hex}@ejemplo.test"
    with admin.begin() as c:
        insertar(
            c, "usuarios", consultorio_id=datos["consultorio"], nombre="Dr. Colega", rol="medico",
            correo=correo, contrasena_hash=HASH,
        )  # fmt: skip
    return _entrar(app_real, correo)


def crear(cliente, datos, **campos):
    return cliente.post("/api/consultas", json={"paciente_id": str(datos["paciente"]), **campos})


def firmada(cliente, datos) -> dict:
    nota = crear(cliente, datos, **COMPLETA).json()
    respuesta = cliente.post(f"/api/consultas/{nota['id']}/firmar")
    assert respuesta.status_code == 200
    return respuesta.json()


def guardar(cliente, nota: dict, **cambios):
    cuerpo = {"version": nota["version"], **cambios}
    return cliente.patch(f"/api/consultas/{nota['id']}", json=cuerpo)


def en_base(admin, nota: dict) -> dict:
    return uno(admin, "SELECT row_to_json(c) FROM consultas c WHERE id = :i", i=nota["id"])


# --- Captura ------------------------------------------------------------------------------------


def test_consulta_nueva_es_borrador_con_secciones(medico, datos):
    respuesta = crear(medico, datos)
    assert respuesta.status_code == 201
    nota = respuesta.json()
    assert (nota["estado"], nota["version"], nota["imc"]) == ("borrador", 1, None)
    assert nota["medico_id"] == str(datos["medico"])
    assert set(nota["signos_vitales"].values()) == {None}
    assert (nota["observaciones"], nota["exploracion"], nota["plan"]) == (None, None, None)
    assert (nota["diagnosticos"], nota["adendas"]) == ([], [])


@pytest.mark.parametrize(
    ("peso", "talla", "imc"),
    [("72", "168", "25.5"), ("70.25", "175.5", "22.8"), ("61.25", "175", "20.0"), ("5", "57", "15.4")],
)  # fmt: skip
def test_calcula_imc_con_peso_y_talla(medico, datos, peso, talla, imc):
    nota = crear(medico, datos, signos_vitales={"peso_kg": peso, "talla_cm": talla}).json()
    assert Decimal(nota["imc"]) == Decimal(imc)


def test_el_imc_redondea_la_mitad_hacia_arriba():
    # 45 kg y 200 cm dan 11.25 exacto: el redondeo bancario lo dejaría en 11.2.
    assert consultas.calcular_imc(Decimal(45), Decimal(200)) == Decimal("11.3")


def test_imc_enviado_por_el_cliente_se_ignora(medico, datos):
    signos = {"peso_kg": "72", "talla_cm": "168", "imc": "99"}
    nota = crear(medico, datos, signos_vitales=signos, imc="99").json()
    assert Decimal(nota["imc"]) == Decimal("25.5")
    nota = guardar(medico, nota, imc="99", signos_vitales={"imc": "99"}).json()
    assert Decimal(nota["imc"]) == Decimal("25.5")


def test_imc_vacio_sin_peso_o_talla(medico, datos):
    nota = crear(medico, datos, signos_vitales={"peso_kg": "72"}).json()
    assert nota["imc"] is None
    nota = guardar(medico, nota, signos_vitales={"talla_cm": "168"}).json()
    assert Decimal(nota["imc"]) == Decimal("25.5")
    nota = guardar(medico, nota, signos_vitales={"peso_kg": None}).json()
    assert nota["imc"] is None


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("ta_sistolica", 301), ("ta_diastolica", 19), ("fc", 19), ("fr", 81), ("temperatura", "45.1"),
        ("spo2", 101), ("peso_kg", "0.4"), ("talla_cm", "251"), ("fc", "rápido"), ("peso_kg", "NaN"),
    ],
)  # fmt: skip
def test_signo_vital_fuera_de_rango_se_rechaza(medico, datos, campo, valor):
    assert crear(medico, datos, signos_vitales={campo: valor}).status_code == 422
    nota = crear(medico, datos).json()
    respuesta = guardar(medico, nota, signos_vitales={campo: valor})
    assert respuesta.status_code == 422
    assert campo in respuesta.json()["detail"][0]["loc"]


def test_guardar_solo_cambia_lo_que_se_manda(medico, datos):
    nota = crear(medico, datos, **COMPLETA, signos_vitales={"fc": 80}).json()
    nueva = guardar(medico, nota, plan="Otro plan", signos_vitales={"fr": 16}).json()
    assert (nueva["plan"], nueva["observaciones"]) == ("Otro plan", COMPLETA["observaciones"])
    assert (nueva["signos_vitales"]["fc"], nueva["signos_vitales"]["fr"]) == (80, 16)
    assert nueva["version"] == nota["version"] + 1
    assert guardar(medico, nueva, plan=None).json()["plan"] is None
    assert guardar(medico, nueva, diagnosticos=None).status_code == 422


def test_guardado_con_version_vieja_se_rechaza(medico, datos):
    nota = crear(medico, datos).json()
    with ThreadPoolExecutor(2) as grupo:
        respuestas = list(grupo.map(lambda p: guardar(medico, nota, plan=p), ["uno", "dos"]))
    assert sorted(r.status_code for r in respuestas) == [200, 409]
    ganador = next(r for r in respuestas if r.status_code == 200).json()
    assert medico.get(f"/api/consultas/{nota['id']}").json()["plan"] == ganador["plan"]


def test_repetir_un_guardado_cuya_respuesta_se_perdio_no_es_conflicto(medico, datos):
    nota = crear(medico, datos).json()
    cambios = {"plan": "Plan", "signos_vitales": {"peso_kg": "72.5"}, "diagnosticos": ["Dx"]}
    primera = guardar(medico, nota, **cambios)
    repetida = guardar(medico, nota, **cambios)
    assert (repetida.status_code, repetida.json()) == (200, primera.json())
    assert guardar(medico, nota, **cambios | {"plan": "Otro"}).status_code == 409


# --- Firma --------------------------------------------------------------------------------------


def test_firma_registra_autor_fecha_y_huella(admin, motor_app, medico, datos):
    signos = {"peso_kg": "72.5", "talla_cm": "168", "temperatura": "36.5"}
    nota = crear(medico, datos, **COMPLETA, signos_vitales=signos).json()
    firma = medico.post(f"/api/consultas/{nota['id']}/firmar").json()
    assert (firma["estado"], firma["adendas"]) == ("firmada", [])
    assert firma["firmada_en"]
    guardada = en_base(admin, nota)
    assert guardada["firmada_por"] == str(datos["medico"])
    # La huella se puede volver a calcular desde lo guardado, y cambia si cambia el contenido.
    with admin.connect() as c:
        fila = c.execute(text("SELECT * FROM consultas WHERE id = :i"), {"i": nota["id"]}).one()
    copia = Consulta(**fila._mapping)
    assert consultas.huella(copia) == guardada["huella_sha256"]
    copia.plan = "otro"
    assert consultas.huella(copia) != guardada["huella_sha256"]


def test_solo_el_medico_puede_firmar(admin, medico, asistente, colega, datos):
    nota = crear(medico, datos, **COMPLETA).json()
    for otro in (asistente, colega):
        assert otro.post(f"/api/consultas/{nota['id']}/firmar").status_code == 403
    assert en_base(admin, nota)["estado"] == "borrador"


@pytest.mark.parametrize(
    ("campos", "faltan"),
    [
        ({}, ["diagnosticos", "observaciones o exploracion", "plan"]),
        ({"diagnosticos": ["Dx"], "plan": "Plan"}, ["observaciones o exploracion"]),
        ({"diagnosticos": ["Dx"], "exploracion": "Blando"}, ["plan"]),
    ],
)
def test_nota_incompleta_no_se_firma(admin, medico, datos, campos, faltan):
    nota = crear(medico, datos, **campos).json()
    respuesta = medico.post(f"/api/consultas/{nota['id']}/firmar")
    assert (respuesta.status_code, respuesta.json()["faltan"]) == (422, faltan)
    assert en_base(admin, nota)["estado"] == "borrador"


def test_no_se_firma_algo_distinto_de_lo_que_se_ve(admin, medico, datos):
    vista = crear(medico, datos, **COMPLETA).json()
    guardar(medico, vista, plan="Cambiado en otra pestaña")
    ruta = f"/api/consultas/{vista['id']}/firmar"
    assert medico.post(ruta, json={"version": vista["version"]}).status_code == 409
    assert en_base(admin, vista)["estado"] == "borrador"
    assert medico.post(ruta, json={"version": vista["version"] + 1}).status_code == 200


def test_nota_firmada_no_se_puede_editar(admin, medico, asistente, colega, datos):
    nota = firmada(medico, datos)
    antes = en_base(admin, nota)
    assert guardar(medico, nota, plan="otro").status_code == 409
    assert guardar(colega, nota, plan="otro").status_code == 409
    assert guardar(asistente, nota, plan="otro").status_code == 403
    assert medico.post(f"/api/consultas/{nota['id']}/descartar").status_code == 409
    assert medico.delete(f"/api/consultas/{nota['id']}").status_code == 405
    assert en_base(admin, nota) == antes


def test_base_rechaza_update_de_nota_firmada(admin, medico, datos):
    nota = firmada(medico, datos)
    for sql in (
        "UPDATE consultas SET plan = 'otro' WHERE id = :i",
        "DELETE FROM consultas WHERE id = :i",
    ):
        with pytest.raises(DBAPIError) as error, admin.begin() as c:
            c.execute(text(sql), {"i": nota["id"]})
        assert error.value.orig.sqlstate == "23001"


def test_firmar_dos_veces_conserva_la_primera_firma(admin, medico, colega, datos):
    nota = firmada(medico, datos)
    segunda = medico.post(f"/api/consultas/{nota['id']}/firmar")
    assert (segunda.status_code, segunda.json()["firmada_en"]) == (200, nota["firmada_en"])
    assert colega.post(f"/api/consultas/{nota['id']}/firmar").status_code == 403
    veces = "SELECT count(*) FROM bitacora WHERE recurso_id = :i AND accion = 'nota_firmada'"
    assert uno(admin, veces, i=nota["id"]) == 1


# --- Adendas ------------------------------------------------------------------------------------


def adenda(cliente, nota, texto="Aclaración ficticia"):
    return cliente.post(f"/api/consultas/{nota['id']}/adendas", json={"texto": texto})


def test_adenda_queda_ligada_a_la_nota_firmada(admin, medico, colega, datos):
    nota = firmada(medico, datos)
    antes = en_base(admin, nota)
    primera = adenda(medico, nota, "Primera")
    assert primera.status_code == 201
    assert primera.json()["consulta_id"] == nota["id"]
    assert primera.json()["autor_id"] == str(datos["medico"])
    assert primera.json()["creada_en"]
    assert adenda(colega, nota, "Segunda").status_code == 201  # cualquier médico del consultorio
    leida = medico.get(f"/api/consultas/{nota['id']}").json()
    assert [a["texto"] for a in leida["adendas"]] == ["Primera", "Segunda"]
    assert en_base(admin, nota) == antes


def test_adenda_solo_en_nota_firmada(medico, datos):
    nota = crear(medico, datos, **COMPLETA).json()
    assert adenda(medico, nota).status_code == 409
    assert adenda(medico, firmada(medico, datos), "   ").status_code == 422


def test_adenda_no_se_edita_ni_se_borra(admin, medico, datos):
    id_ = adenda(medico, firmada(medico, datos)).json()["id"]
    for sql in ("UPDATE adendas SET texto = 'x' WHERE id = :i", "DELETE FROM adendas WHERE id=:i"):
        with pytest.raises(DBAPIError), admin.begin() as c:
            c.execute(text(sql), {"i": id_})


def test_asistente_no_agrega_adendas(medico, asistente, datos):
    assert adenda(asistente, firmada(medico, datos)).status_code == 403


# --- Descarte, historial y bitácora ---------------------------------------------------------------


def historial(cliente, datos) -> list[dict]:
    respuesta = cliente.get("/api/consultas", params={"paciente_id": str(datos["paciente"])})
    assert respuesta.status_code == 200
    return respuesta.json()


def test_borrador_descartado_no_aparece_en_el_historial(admin, medico, colega, datos):
    queda, fuera = crear(medico, datos).json(), crear(medico, datos).json()
    ruta = f"/api/consultas/{fuera['id']}/descartar"
    assert colega.post(ruta).status_code == 403
    assert medico.post(ruta).json()["estado"] == "descartada"
    assert [n["id"] for n in historial(medico, datos)] == [queda["id"]]
    assert en_base(admin, fuera)["estado"] == "descartada"  # sigue en la base
    assert guardar(medico, fuera, plan="x").status_code == 409
    assert medico.post(f"/api/consultas/{fuera['id']}/firmar").status_code == 409


def test_el_historial_muestra_lo_reciente_primero(medico, asistente, datos):
    primera, segunda = firmada(medico, datos), crear(medico, datos).json()
    lista = historial(asistente, datos)
    assert [n["id"] for n in lista] == [segunda["id"], primera["id"]]
    assert lista[1]["diagnosticos"] == COMPLETA["diagnosticos"]
    assert lista[1]["paciente_nombre"] == "Paciente Ficticia"


def test_firma_y_adenda_quedan_en_bitacora(admin, medico, datos):
    nota = firmada(medico, datos)
    adenda(medico, nota, "Texto clínico ficticio")
    with admin.connect() as c:
        filas = c.execute(
            text("SELECT accion, usuario_id, datos::text FROM bitacora WHERE consultorio_id = :c"),
            {"c": datos["consultorio"]},
        ).all()
    assert {f.accion for f in filas} >= {"nota_firmada", "adenda_creada"}
    assert all(f.usuario_id == datos["medico"] for f in filas)
    assert "ficticio" not in str(filas)


# --- Permisos y aislamiento -----------------------------------------------------------------------


def test_la_asistente_lee_pero_no_escribe(medico, asistente, datos):
    nota = crear(medico, datos).json()
    assert asistente.get(f"/api/consultas/{nota['id']}").status_code == 200
    assert crear(asistente, datos).status_code == 403
    assert guardar(asistente, nota, plan="x").status_code == 403


def test_un_colega_no_edita_el_borrador_ajeno(medico, colega, datos):
    assert guardar(colega, crear(medico, datos).json(), plan="x").status_code == 403


def test_otro_consultorio_no_ve_ni_toca_la_nota(admin, app_real, medico, datos):
    nota = firmada(medico, datos)
    ajeno = crear_consultorio(admin)
    otro = _entrar(app_real, ajeno["correo_medico"])
    ruta = f"/api/consultas/{nota['id']}"
    assert otro.get(ruta).status_code == 404
    assert guardar(otro, nota, plan="x").status_code == 404
    assert otro.post(f"{ruta}/firmar").status_code == 404
    assert adenda(otro, nota).status_code == 404
    assert historial(otro, datos) == []
    assert crear(otro, datos).status_code == 404


def test_la_cita_debe_ser_del_mismo_paciente(admin, medico, datos):
    with admin.begin() as c:
        comun = {"consultorio_id": datos["consultorio"]}
        otra = insertar(c, "pacientes", nombre="Otra Ficticia", **comun)
        sede = insertar(c, "sedes", nombre="Sede", **comun)
        citas = [
            insertar(
                c, "citas", medico_id=datos["medico"], sede_id=sede, paciente_id=paciente,
                inicio=f"2027-01-0{dia} 10:00+00", fin=f"2027-01-0{dia} 11:00+00", tipo="consulta",
                **comun,
            )
            for dia, paciente in enumerate((datos["paciente"], otra), 1)
        ]  # fmt: skip
    assert crear(medico, datos, cita_id=str(citas[0])).json()["cita_id"] == str(citas[0])
    assert crear(medico, datos, cita_id=str(citas[1])).status_code == 404
