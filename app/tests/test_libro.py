"""Libro de cargos y pagos (QRX-022, spec 003). Los montos son ficticios y van en centavos.

Los casos L1 a L19 y T1 a T6 son las filas de «Casos numéricos» de la spec.
"""

import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.services import libro
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    cambiar,
    cliente_de,
    crear_consultorio,
    datos,
    entrar,
    insertar,
    motor_app,
    uno,
)

# ruff: noqa: F811

TABLAS = ("cargos", "lineas_cargo", "pagos", "aplicaciones", "llaves_idempotencia")


def _entrar(app_real, datos, rol):
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos[f"correo_{rol}"]).status_code == 200
    return cliente


@pytest.fixture
def asistente(app_real, datos):
    return _entrar(app_real, datos, "asistente")


@pytest.fixture
def medico(app_real, datos):
    return _entrar(app_real, datos, "medico")


@pytest.fixture
def caso(admin, datos):
    return nuevo_caso(admin, datos)


def nuevo_caso(admin, datos, paciente=None):
    with admin.begin() as c:
        return insertar(
            c, "casos", consultorio_id=datos["consultorio"], medico_id=datos["medico"],
            paciente_id=paciente or datos["paciente"], procedimiento="Colecistectomía ficticia",
            fecha=datetime(2027, 3, 4, 15, tzinfo=UTC), origen="programada",
        )  # fmt: skip


def nueva_consulta(admin, datos, paciente=None):
    with admin.begin() as c:
        return insertar(
            c, "consultas", consultorio_id=datos["consultorio"], medico_id=datos["medico"],
            paciente_id=paciente or datos["paciente"],
        )  # fmt: skip


def otro_paciente(admin, datos):
    with admin.begin() as c:
        return insertar(c, "pacientes", consultorio_id=datos["consultorio"], nombre="Otra Ficticia")


def linea(precio, cantidad=1, responsable="paciente", concepto="Concepto ficticio", **extra):
    return {
        "concepto": concepto, "cantidad": cantidad, "precio_centavos": precio,
        "responsable": responsable, **extra,
    }  # fmt: skip


def cobrar(cliente, datos, caso, *lineas, **cambios):
    cuerpo = {
        "paciente_id": str(datos["paciente"]), "origen_tipo": "cirugia", "origen_id": str(caso),
        "lineas": list(lineas),
    }  # fmt: skip
    return cliente.post("/api/cargos", json=cuerpo | cambios)


def cargo_ok(cliente, datos, caso, *lineas, **cambios) -> dict:
    respuesta = cobrar(cliente, datos, caso, *lineas, **cambios)
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def pagar(cliente, datos, monto, llave=None, **cambios):
    cuerpo = {
        "paciente_id": str(datos["paciente"]), "pagador": "paciente", "forma": "efectivo",
        "monto_centavos": monto,
    }  # fmt: skip
    return cliente.post(
        "/api/pagos",
        json=cuerpo | cambios,
        headers={"Idempotency-Key": llave or str(uuid.uuid4())},
    )


def pago_ok(cliente, datos, monto, **cambios) -> dict:
    respuesta = pagar(cliente, datos, monto, **cambios)
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def revertir_pago(cliente, pago_id, motivo="Se capturó mal", llave=None):
    return cliente.post(
        f"/api/pagos/{pago_id}/revertir",
        json={"motivo": motivo},
        headers={"Idempotency-Key": llave or str(uuid.uuid4())},
    )


def revertir_linea(cliente, linea_id, motivo="Se capturó mal"):
    return cliente.post(f"/api/lineas/{linea_id}/revertir", json={"motivo": motivo})


def leer(cliente, cargo) -> dict:
    respuesta = cliente.get(f"/api/cargos/{cargo['id']}")
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def saldos(cliente, cargo) -> list[int]:
    return [x["saldo_centavos"] for x in leer(cliente, cargo)["lineas"]]


def cuenta(cliente, datos, paciente=None) -> dict:
    respuesta = cliente.get(f"/api/pacientes/{paciente or datos['paciente']}/estado-cuenta")
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def a_favor(cliente, datos, pagador="paciente") -> int:
    filas = {f["pagador"]: f["saldo_centavos"] for f in cuenta(cliente, datos)["a_favor"]}
    return filas[pagador]


def cuantos(admin, datos, tabla) -> int:
    return uno(
        admin, f"SELECT count(*) FROM {tabla} WHERE consultorio_id = :c", c=datos["consultorio"]
    )


def foto(admin, datos) -> dict:
    return {t: cuantos(admin, datos, t) for t in TABLAS}


def acciones(admin, datos) -> list[str]:
    with admin.connect() as c:
        return list(
            c.scalars(
                text("SELECT accion FROM bitacora WHERE consultorio_id = :c ORDER BY creada_en"),
                {"c": datos["consultorio"]},
            )
        )


def rechazo(respuesta, estado: int, codigo: str) -> dict:
    assert (respuesta.status_code, respuesta.json().get("codigo")) == (estado, codigo), (
        respuesta.text
    )
    return respuesta.json()


# --- Cargos y saldos ----------------------------------------------------------------------------


def test_saldo_es_cargos_menos_pagos_aplicados(asistente, datos, caso):
    # L1 y L2
    primero = cargo_ok(asistente, datos, caso, linea(80000))
    assert (primero["total_centavos"], primero["saldo_centavos"]) == (80000, 80000)
    pago_ok(asistente, datos, 80000)
    assert leer(asistente, primero)["saldo_centavos"] == 0
    assert a_favor(asistente, datos) == 0

    # L3
    segundo = cargo_ok(asistente, datos, caso, linea(35000, 2), linea(80000))
    destino = [{"linea_id": segundo["lineas"][0]["id"], "monto_centavos": 50000}]
    pago_ok(asistente, datos, 50000, aplicaciones=destino)
    actual = leer(asistente, segundo)
    assert actual["total_centavos"] == 150000
    assert [x["saldo_centavos"] for x in actual["lineas"]] == [20000, 80000]
    assert actual["saldo_centavos"] == 100000

    estado = cuenta(asistente, datos)
    assert estado["saldo_centavos"] == 100000
    por_responsable = {s["responsable"]: s["saldo_centavos"] for s in estado["por_responsable"]}
    assert por_responsable == {"paciente": 100000, "aseguradora": 0}


def test_cargo_exige_origen_y_lineas(asistente, admin, datos, caso):
    antes = foto(admin, datos)
    assert cobrar(asistente, datos, caso).status_code == 422
    assert cobrar(asistente, datos, caso, linea(100), origen_tipo="receta").status_code == 422
    assert cobrar(asistente, datos, caso, linea(100, 0)).status_code == 422
    assert cobrar(asistente, datos, caso, linea(100, concepto="  ")).status_code == 422
    assert cobrar(asistente, datos, caso, linea(100, responsable="otro")).status_code == 422
    # El origen debe existir y ser del mismo tipo y paciente.
    assert cobrar(asistente, datos, uuid.uuid4(), linea(100)).status_code == 404
    assert cobrar(asistente, datos, caso, linea(100), origen_tipo="consulta").status_code == 404
    ajeno = nuevo_caso(admin, datos, otro_paciente(admin, datos))
    rechazo(cobrar(asistente, datos, ajeno, linea(100)), 422, "origen_de_otro_paciente")
    assert foto(admin, datos) == antes

    consulta = nueva_consulta(admin, datos)
    hecho = cargo_ok(asistente, datos, consulta, linea(100), origen_tipo="consulta")
    assert (hecho["origen_tipo"], hecho["origen_id"]) == ("consulta", str(consulta))


@pytest.mark.parametrize("monto", [800.5, 80000.0, "80000", -1, True, 100_000_000_001])
def test_monto_no_entero_se_rechaza(asistente, admin, datos, caso, monto):
    antes = foto(admin, datos)
    assert cobrar(asistente, datos, caso, linea(monto)).status_code == 422
    assert pagar(asistente, datos, monto).status_code == 422
    assert foto(admin, datos) == antes


def test_pago_en_cero_y_cantidad_no_entera_se_rechazan(asistente, admin, datos, caso):
    antes = foto(admin, datos)
    assert pagar(asistente, datos, 0).status_code == 422
    assert cobrar(asistente, datos, caso, linea(100, "2")).status_code == 422
    assert cobrar(asistente, datos, caso, linea(100, 1.0)).status_code == 422
    # Cada factor cabe, pero el importe de la línea pasa del máximo.
    assert cobrar(asistente, datos, caso, linea(100_000_000_000, 2)).status_code == 422
    assert foto(admin, datos) == antes


def test_saldo_de_linea_nunca_es_negativo(asistente, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000), linea(35000))
    assert revertir_linea(asistente, cargo["lineas"][1]["id"]).status_code == 201
    for monto in (50000, 50000, 50000):
        pago_ok(asistente, datos, monto)
        assert all(s >= 0 for s in saldos(asistente, cargo))
    assert saldos(asistente, cargo) == [0, 0, 0]
    assert a_favor(asistente, datos) == 70000


def test_libro_no_permite_editar_ni_borrar(asistente, motor_app, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    pago = pago_ok(asistente, datos, 50000)
    for ruta in (f"/api/cargos/{cargo['id']}", f"/api/pagos/{pago['id']}"):
        for metodo in ("PUT", "PATCH", "DELETE"):
            assert asistente.request(metodo, ruta, json={}).status_code in (404, 405)
    for tabla in TABLAS:
        for orden in (f"UPDATE {tabla} SET id = id", f"DELETE FROM {tabla}"):
            with pytest.raises(DBAPIError, match="permission denied"), motor_app.begin() as c:
                c.execute(text(orden))


def test_reverso_de_linea_la_deja_en_cero(asistente, admin, datos, caso):
    # L13
    cargo = cargo_ok(asistente, datos, caso, linea(80000), linea(35000))
    assert cargo["total_centavos"] == 115000
    assert revertir_linea(asistente, cargo["lineas"][1]["id"]).status_code == 201
    actual = leer(asistente, cargo)
    assert (actual["total_centavos"], actual["saldo_centavos"]) == (80000, 80000)
    importes = [x["cantidad"] * x["precio_centavos"] for x in actual["lineas"]]
    assert importes == [80000, 35000, -35000]
    assert [x["saldo_centavos"] for x in actual["lineas"]] == [80000, 0, 0]
    assert [x["vigente"] for x in actual["lineas"]] == [True, False, False]
    assert actual["lineas"][2]["revierte_id"] == actual["lineas"][1]["id"]
    assert actual["lineas"][2]["motivo"] == "Se capturó mal"
    assert "linea.revertida" in acciones(admin, datos)


def test_no_se_revierte_dos_veces(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000), linea(35000))
    pago = pago_ok(asistente, datos, 80000)
    primera, segunda = (x["id"] for x in cargo["lineas"])
    rechazo(revertir_linea(asistente, primera), 409, "linea_con_pagos")

    reverso = revertir_linea(asistente, segunda).json()["lineas"][2]["id"]
    antes = foto(admin, datos)
    rechazo(revertir_linea(asistente, segunda), 409, "ya_revertido")
    rechazo(revertir_linea(asistente, reverso), 409, "ya_revertido")
    assert foto(admin, datos) == antes

    contrario = revertir_pago(asistente, pago["id"]).json()["id"]
    antes = foto(admin, datos)
    rechazo(revertir_pago(asistente, pago["id"]), 409, "ya_revertido")
    rechazo(revertir_pago(asistente, contrario), 409, "ya_revertido")
    assert foto(admin, datos) == antes


def test_detalle_de_cobro_muestra_origen_y_responsable(asistente, medico, admin, datos, caso):
    cambiar(admin, "UPDATE usuarios SET nombre = 'Asistente Ficticia' WHERE id = :u", u=datos["asistente"])  # fmt: skip
    cargo = cargo_ok(
        asistente, datos, caso,
        linea(80000, concepto="Honorarios", descripcion_interna="Nota interna"),
        linea(20000, responsable="aseguradora", concepto="Ayudantía"),
    )  # fmt: skip
    pago_ok(asistente, datos, 30000)
    actual = leer(medico, cargo)
    assert actual["origen_titulo"] == "Colecistectomía ficticia"
    assert actual["origen_fecha"].startswith("2027-03-04")
    una, otra = actual["lineas"]
    assert (una["concepto"], una["responsable"]) == ("Honorarios", "paciente")
    assert (otra["concepto"], otra["responsable"]) == ("Ayudantía", "aseguradora")
    assert una["registrada_por"] == otra["registrada_por"] == "Asistente Ficticia"
    (aplicacion,) = actual["aplicaciones"]
    assert (aplicacion["linea_id"], aplicacion["monto_centavos"]) == (una["id"], 30000)
    assert aplicacion["registrada_por"] == "Asistente Ficticia"
    (pago,) = cuenta(medico, datos)["pagos"]
    assert pago["recibido_por_nombre"] == "Asistente Ficticia"
    assert {s["responsable"]: s["total_centavos"] for s in actual["por_responsable"]} == {
        "paciente": 80000, "aseguradora": 20000,
    }  # fmt: skip


def test_linea_revertida_no_recibe_pagos(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000), linea(35000))
    muerta = cargo["lineas"][1]["id"]
    reverso = revertir_linea(asistente, muerta).json()["lineas"][2]["id"]

    # L17
    antes = foto(admin, datos)
    for destino in (muerta, reverso):
        aplicaciones = [{"linea_id": destino, "monto_centavos": 35000}]
        rechazo(pagar(asistente, datos, 35000, aplicaciones=aplicaciones), 422, "linea_no_vigente")
    assert foto(admin, datos) == antes
    assert leer(asistente, cargo)["saldo_centavos"] == 80000

    # L16
    pago_ok(asistente, datos, 115000)
    actual = leer(asistente, cargo)
    assert [(a["linea_id"], a["monto_centavos"]) for a in actual["aplicaciones"]] == [
        (cargo["lineas"][0]["id"], 80000)
    ]
    assert actual["saldo_centavos"] == 0
    assert a_favor(asistente, datos) == 35000


def test_agregar_linea_a_un_cargo(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    respuesta = asistente.post(f"/api/cargos/{cargo['id']}/lineas", json=linea(20000))
    assert respuesta.status_code == 201
    actual = respuesta.json()
    assert [x["precio_centavos"] for x in actual["lineas"]] == [80000, 20000]
    assert actual["saldo_centavos"] == 100000
    ajeno = asistente.post(f"/api/cargos/{uuid.uuid4()}/lineas", json=linea(20000))
    assert ajeno.status_code == 404


# --- Pagos --------------------------------------------------------------------------------------


def test_pago_registra_quien_cobro_desde_la_sesion(asistente, admin, datos):
    pago = pago_ok(asistente, datos, 80000)
    assert pago["recibido_por"] == str(datos["asistente"])
    cuando = datetime.fromisoformat(pago["recibido_en"])
    assert abs((datetime.now(UTC) - cuando).total_seconds()) < 60
    assert pago["fecha_caja"] == str(cuando.astimezone(ZoneInfo("America/Mexico_City")).date())
    antes = foto(admin, datos)
    for campo, valor in (
        ("recibido_por", str(datos["medico"])),
        ("recibido_en", "2020-01-01T00:00:00Z"),
        ("fecha_caja", "2020-01-01"),
        ("consultorio_id", str(uuid.uuid4())),
    ):
        assert pagar(asistente, datos, 100, **{campo: valor}).status_code == 422
    assert foto(admin, datos) == antes


def test_aplicacion_no_excede_saldo_de_linea(asistente, admin, datos, caso):
    # L11
    cargo = cargo_ok(asistente, datos, caso, linea(35000, 2), linea(80000))
    una, otra = (x["id"] for x in cargo["lineas"])
    pago_ok(asistente, datos, 50000, aplicaciones=[{"linea_id": una, "monto_centavos": 50000}])
    antes = foto(admin, datos)

    def intento(monto, *destinos):
        aplicaciones = [{"linea_id": i, "monto_centavos": m} for i, m in destinos]
        return pagar(asistente, datos, monto, aplicaciones=aplicaciones)

    rechazo(intento(30000, (una, 30000)), 422, "aplicacion_excede_saldo")
    # La misma línea dos veces: cada parte cabe, la suma no.
    rechazo(intento(30000, (una, 15000), (una, 15000)), 422, "aplicacion_excede_saldo")
    rechazo(intento(30000, (una, 10000), (otra, 30000)), 422, "aplicacion_excede_pago")
    assert foto(admin, datos) == antes
    assert saldos(asistente, cargo) == [20000, 80000]


def test_pago_sin_destino_se_aplica_a_la_linea_mas_antigua(asistente, datos, caso):
    viejo = cargo_ok(asistente, datos, caso, linea(10000), linea(20000))
    nuevo = cargo_ok(asistente, datos, caso, linea(30000))
    pago_ok(asistente, datos, 25000, aplicaciones=[])
    assert (saldos(asistente, viejo), saldos(asistente, nuevo)) == ([0, 5000], [30000])
    pago_ok(asistente, datos, 25000)
    assert (saldos(asistente, viejo), saldos(asistente, nuevo)) == ([0, 0], [10000])


def test_deducible_lo_paga_el_paciente(asistente, admin, datos, caso):
    # L12
    cargo = cargo_ok(asistente, datos, caso, linea(150000, concepto="Deducible"))
    destino = [{"linea_id": cargo["lineas"][0]["id"], "monto_centavos": 150000}]
    aseguradora = {"pagador": "aseguradora", "forma": "transferencia", "referencia": "AXA-F-1"}
    antes = foto(admin, datos)
    rechazo(
        pagar(asistente, datos, 150000, aplicaciones=destino, **aseguradora),
        422, "pagador_no_coincide",
    )  # fmt: skip
    assert foto(admin, datos) == antes
    # Sin destino tampoco la toca: queda a favor de la aseguradora.
    pago_ok(asistente, datos, 150000, **aseguradora)
    assert leer(asistente, cargo)["saldo_centavos"] == 150000
    assert (a_favor(asistente, datos, "aseguradora"), a_favor(asistente, datos)) == (150000, 0)
    pago_ok(asistente, datos, 150000)
    assert leer(asistente, cargo)["saldo_centavos"] == 0


@pytest.mark.parametrize("forma", ["tarjeta", "transferencia", "cheque"])
def test_pago_no_efectivo_exige_referencia(asistente, admin, datos, forma):
    antes = foto(admin, datos)
    for referencia in (None, "", "   "):
        rechazo(
            pagar(asistente, datos, 100, forma=forma, referencia=referencia),
            422, "falta_referencia",
        )  # fmt: skip
    assert foto(admin, datos) == antes
    assert pago_ok(asistente, datos, 100, forma=forma, referencia="R-1")["referencia"] == "R-1"


def test_pago_publica_evento_sin_datos_del_paciente(asistente, admin, datos):
    pago = pago_ok(asistente, datos, 80000, referencia="REF-SECRETA")
    reverso = revertir_pago(asistente, pago["id"]).json()
    with admin.connect() as c:
        filas = c.execute(
            text("SELECT datos FROM eventos WHERE consultorio_id = :c AND tipo = 'pago.registrado' ORDER BY creado_en"),
            {"c": datos["consultorio"]},
        ).scalars()  # fmt: skip
        eventos = list(filas)
    paciente = str(datos["paciente"])
    assert eventos == [
        {"pago_id": pago["id"], "paciente_id": paciente, "es_reverso": False},
        {"pago_id": reverso["id"], "paciente_id": paciente, "es_reverso": True},
    ]


def test_reverso_de_pago_restaura_el_saldo(asistente, admin, datos, caso):
    # L10
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    pago = pago_ok(asistente, datos, 80000)
    respuesta = revertir_pago(asistente, pago["id"])
    assert respuesta.status_code == 201
    reverso = respuesta.json()
    assert (reverso["monto_centavos"], reverso["forma"]) == (-80000, "efectivo")
    assert reverso["revierte_id"] == pago["id"]
    estado = cuenta(asistente, datos)
    assert (estado["saldo_centavos"], a_favor(asistente, datos)) == (80000, 0)
    assert sorted(p["monto_centavos"] for p in estado["pagos"]) == [-80000, 80000]
    assert [(p["vigente"], p["sin_aplicar_centavos"]) for p in estado["pagos"]] == [(False, 0)] * 2
    assert sum(a["monto_centavos"] for a in leer(asistente, cargo)["aplicaciones"]) == 0
    assert "pago.revertido" in acciones(admin, datos)


@pytest.mark.parametrize("cuerpo", [{}, {"motivo": ""}, {"motivo": "   "}])
def test_reverso_exige_motivo(asistente, admin, datos, caso, cuerpo):
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    pago = pago_ok(asistente, datos, 100)
    antes = foto(admin, datos)
    llave = {"Idempotency-Key": str(uuid.uuid4())}
    ruta = f"/api/pagos/{pago['id']}/revertir"
    assert asistente.post(ruta, json=cuerpo, headers=llave).status_code == 422
    ruta = f"/api/lineas/{cargo['lineas'][0]['id']}/revertir"
    assert asistente.post(ruta, json=cuerpo).status_code == 422
    assert foto(admin, datos) == antes


def test_pago_en_dia_cerrado_se_rechaza(asistente, admin, datos):
    # C6. Una petición que ya se había registrado se repite aunque el día esté cerrado.
    llave = str(uuid.uuid4())
    pago = pagar(asistente, datos, 100, llave=llave).json()
    with admin.begin() as c:
        insertar(
            c, "cortes", consultorio_id=datos["consultorio"], fecha=pago["fecha_caja"],
            cerrado_por=datos["asistente"],
        )  # fmt: skip
    antes = foto(admin, datos)
    rechazo(pagar(asistente, datos, 100), 409, "corte_cerrado")
    rechazo(revertir_pago(asistente, pago["id"]), 409, "corte_cerrado")
    repetida = pagar(asistente, datos, 100, llave=llave)
    assert (repetida.status_code, repetida.json()["id"]) == (200, pago["id"])
    assert foto(admin, datos) == antes


# --- Anticipos y parcialidades ------------------------------------------------------------------


def test_anticipo_queda_como_saldo_a_favor(asistente, datos, caso):
    # L5
    cargo = cargo_ok(asistente, datos, caso, linea(100000))
    pago_ok(asistente, datos, 120000)
    assert leer(asistente, cargo)["saldo_centavos"] == 0
    assert a_favor(asistente, datos) == 20000


def test_anticipo_se_aplica_al_primer_cargo(asistente, admin, datos, caso):
    # L6
    pago_ok(asistente, datos, 500000)
    assert a_favor(asistente, datos) == 500000
    assert cargo_ok(asistente, datos, caso, linea(1200000))["saldo_centavos"] == 700000
    assert a_favor(asistente, datos) == 0

    # L7
    segundo = datos | {"paciente": otro_paciente(admin, datos)}
    su_caso = nuevo_caso(admin, segundo)
    pago_ok(asistente, segundo, 500000)
    assert cargo_ok(asistente, segundo, su_caso, linea(80000))["saldo_centavos"] == 0
    assert a_favor(asistente, segundo) == 420000
    assert cargo_ok(asistente, segundo, su_caso, linea(300000))["saldo_centavos"] == 0
    assert a_favor(asistente, segundo) == 120000

    # L8
    tercero = datos | {"paciente": otro_paciente(admin, datos)}
    su_caso = nuevo_caso(admin, tercero)
    pago_ok(asistente, tercero, 100000)
    mixto = cargo_ok(
        asistente, tercero, su_caso, linea(300000, responsable="aseguradora"), linea(300000)
    )
    assert [x["saldo_centavos"] for x in mixto["lineas"]] == [300000, 200000]
    assert a_favor(asistente, tercero) == 0


def test_el_anticipo_mas_antiguo_se_usa_primero(asistente, datos, caso):
    viejo, nuevo = pago_ok(asistente, datos, 30000), pago_ok(asistente, datos, 30000)
    cargo_ok(asistente, datos, caso, linea(20000), linea(25000))
    libres = {p["id"]: p["sin_aplicar_centavos"] for p in cuenta(asistente, datos)["pagos"]}
    assert libres == {viejo["id"]: 0, nuevo["id"]: 15000}


def test_saldo_a_favor_es_pagos_menos_aplicaciones(asistente, admin, datos, caso):
    cargo_ok(asistente, datos, caso, linea(100000))
    pagos = [pago_ok(asistente, datos, m) for m in (70000, 60000, 5000)]
    revertir_pago(asistente, pagos[0]["id"])
    por_filas = uno(
        admin,
        "SELECT (SELECT coalesce(sum(monto_centavos), 0) FROM pagos WHERE paciente_id = :p) - "
        "(SELECT coalesce(sum(a.monto_centavos), 0) FROM aplicaciones a "
        "JOIN pagos p ON p.id = a.pago_id WHERE p.paciente_id = :p)",
        p=datos["paciente"],
    )
    assert a_favor(asistente, datos) == por_filas == 35000
    for p in cuenta(asistente, datos)["pagos"]:
        assert 0 <= p["sin_aplicar_centavos"] <= max(p["monto_centavos"], 0)


def test_pago_revertido_no_se_aplica(asistente, admin, datos, caso):
    # L18
    cargo_ok(asistente, datos, caso, linea(80000))
    pago = pago_ok(asistente, datos, 80000)
    reverso = revertir_pago(asistente, pago["id"]).json()
    nuevo = cargo_ok(asistente, datos, caso, linea(80000))
    assert nuevo["saldo_centavos"] == 80000
    assert cuenta(asistente, datos)["saldo_centavos"] == 160000
    assert a_favor(asistente, datos) == 0
    antes = foto(admin, datos)
    destino = [{"linea_id": nuevo["lineas"][0]["id"], "monto_centavos": 80000}]
    for origen in (pago, reverso):
        respuesta = asistente.post(
            f"/api/pagos/{origen['id']}/aplicaciones", json={"aplicaciones": destino}
        )
        rechazo(respuesta, 422, "pago_no_vigente")
    rechazo(revertir_pago(asistente, pago["id"]), 409, "ya_revertido")
    assert foto(admin, datos) == antes


def test_aplicar_el_saldo_a_favor_de_un_pago(asistente, admin, datos, caso):
    pago = pago_ok(asistente, datos, 50000)
    cargo = cargo_ok(asistente, datos, caso, linea(10000))
    asistente.post(f"/api/cargos/{cargo['id']}/lineas", json=linea(60000))
    nueva = leer(asistente, cargo)["lineas"][1]["id"]
    ruta = f"/api/pagos/{pago['id']}/aplicaciones"

    def aplicar(monto):
        cuerpo = {"aplicaciones": [{"linea_id": nueva, "monto_centavos": monto}]}
        return asistente.post(ruta, json=cuerpo)

    rechazo(aplicar(40001), 422, "aplicacion_excede_pago")
    assert aplicar(40000).status_code == 201
    assert saldos(asistente, cargo) == [0, 20000]
    assert a_favor(asistente, datos) == 0
    assert asistente.post(ruta, json={"aplicaciones": []}).status_code == 422
    perdido = asistente.post(
        f"/api/pagos/{uuid.uuid4()}/aplicaciones",
        json={"aplicaciones": [{"linea_id": nueva, "monto_centavos": 1}]},
    )
    assert perdido.status_code == 404


def test_parcialidades_dejan_saldo_correcto(asistente, admin, datos, caso):
    # L4
    cargo = cargo_ok(asistente, datos, caso, linea(1200000))
    vistos = []
    for _ in range(3):
        pago_ok(asistente, datos, 400000)
        vistos.append(leer(asistente, cargo)["saldo_centavos"])
    assert vistos == [800000, 400000, 0]
    # L9
    cargo = cargo_ok(asistente, datos, caso, linea(1000000))
    vistos = []
    for monto in (333334, 333333, 333333):
        pago_ok(asistente, datos, monto)
        vistos.append(leer(asistente, cargo)["saldo_centavos"])
    assert vistos == [666666, 333333, 0]


# --- Duplicados ---------------------------------------------------------------------------------


def test_reintento_con_la_misma_llave_no_duplica(asistente, admin, datos, caso):
    # L15
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    llave = str(uuid.uuid4())
    primera = pagar(asistente, datos, 80000, llave=llave)
    segunda = pagar(asistente, datos, 80000, llave=llave)
    assert (primera.status_code, segunda.status_code) == (201, 200)
    assert primera.json() == segunda.json()
    assert cuantos(admin, datos, "pagos") == 1
    assert leer(asistente, cargo)["saldo_centavos"] == 0

    llave = str(uuid.uuid4())
    vez = [revertir_pago(asistente, primera.json()["id"], llave=llave) for _ in range(2)]
    assert [r.status_code for r in vez] == [201, 200]
    assert vez[0].json()["id"] == vez[1].json()["id"]
    assert cuantos(admin, datos, "pagos") == 2


def test_misma_llave_con_otro_cuerpo_se_rechaza(asistente, admin, datos):
    llave = str(uuid.uuid4())
    pago = pagar(asistente, datos, 80000, llave=llave).json()
    otro = pago_ok(asistente, datos, 100)
    antes = foto(admin, datos)
    rechazo(pagar(asistente, datos, 80001, llave=llave), 409, "llave_reutilizada")
    rechazo(revertir_pago(asistente, pago["id"], llave=llave), 409, "llave_reutilizada")
    assert foto(admin, datos) == antes
    # El mismo cuerpo sobre otro pago también es otra petición.
    llave = str(uuid.uuid4())
    assert revertir_pago(asistente, pago["id"], llave=llave).status_code == 201
    rechazo(revertir_pago(asistente, otro["id"], llave=llave), 409, "llave_reutilizada")


@pytest.mark.parametrize("cabeceras", [{}, {"Idempotency-Key": ""}, {"Idempotency-Key": "abc"}])
def test_pago_sin_llave_de_idempotencia_se_rechaza(asistente, admin, datos, cabeceras):
    pago = pago_ok(asistente, datos, 100)
    antes = foto(admin, datos)
    cuerpo = {
        "paciente_id": str(datos["paciente"]), "pagador": "paciente", "forma": "efectivo",
        "monto_centavos": 100,
    }  # fmt: skip
    rechazo(asistente.post("/api/pagos", json=cuerpo, headers=cabeceras), 400, "falta_llave")
    ruta = f"/api/pagos/{pago['id']}/revertir"
    rechazo(asistente.post(ruta, json={"motivo": "x"}, headers=cabeceras), 400, "falta_llave")
    assert foto(admin, datos) == antes


def test_el_cargo_acepta_llave_para_no_duplicarse(asistente, admin, datos, caso):
    cuerpo = {
        "paciente_id": str(datos["paciente"]), "origen_tipo": "cirugia", "origen_id": str(caso),
        "lineas": [linea(80000)],
    }  # fmt: skip
    llave = {"Idempotency-Key": str(uuid.uuid4())}
    vez = [asistente.post("/api/cargos", json=cuerpo, headers=llave) for _ in range(2)]
    assert [r.status_code for r in vez] == [201, 200]
    assert vez[0].json()["id"] == vez[1].json()["id"]
    assert cuantos(admin, datos, "cargos") == 1

    cargo, pago = vez[0].json(), pago_ok(asistente, datos, 100000)
    llave = {"Idempotency-Key": str(uuid.uuid4())}
    ruta = f"/api/cargos/{cargo['id']}/lineas"
    vez = [asistente.post(ruta, json=linea(50000), headers=llave) for _ in range(2)]
    assert [r.status_code for r in vez] == [201, 200]
    assert len(leer(asistente, cargo)["lineas"]) == 2

    destino = {"linea_id": vez[0].json()["lineas"][1]["id"], "monto_centavos": 5000}
    llave = {"Idempotency-Key": str(uuid.uuid4())}
    ruta = f"/api/pagos/{pago['id']}/aplicaciones"
    vez = [asistente.post(ruta, json={"aplicaciones": [destino]}, headers=llave) for _ in range(2)]
    assert [r.status_code for r in vez] == [201, 200]
    assert saldos(asistente, cargo) == [0, 45000]


def test_pago_duplicado_no_se_aplica_dos_veces(asistente, admin, datos, caso):
    # L14
    cargo = cargo_ok(asistente, datos, caso, linea(250000))
    transferencia = {"forma": "transferencia"}
    primero = pago_ok(asistente, datos, 250000, referencia="TRF-0001", **transferencia)
    antes = foto(admin, datos)
    otra = pagar(asistente, datos, 250000, referencia=" trf-0001 ", **transferencia)
    assert rechazo(otra, 409, "pago_duplicado")["pago_id"] == primero["id"]
    assert foto(admin, datos) == antes
    assert leer(asistente, cargo)["saldo_centavos"] == 0
    assert a_favor(asistente, datos) == 0
    # El rechazo queda en la bitácora aunque no haya movimiento.
    assert "pago.duplicado_rechazado" in acciones(admin, datos)
    # Otra forma u otro paciente no es el mismo depósito.
    pago_ok(asistente, datos, 100, referencia="TRF-0001", forma="cheque")
    vecino = datos | {"paciente": otro_paciente(admin, datos)}
    pago_ok(asistente, vecino, 100, referencia="TRF-0001", **transferencia)


def test_pago_sin_referencia_no_es_duplicado(asistente, datos, caso):
    # L19
    cargo = cargo_ok(asistente, datos, caso, linea(160000))
    pago_ok(asistente, datos, 80000)
    pago_ok(asistente, datos, 80000, referencia="  ")
    assert len(cuenta(asistente, datos)["pagos"]) == 2
    assert leer(asistente, cargo)["saldo_centavos"] == 0
    assert a_favor(asistente, datos) == 0


def test_dos_peticiones_simultaneas_registran_un_pago(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    llave = str(uuid.uuid4())
    with ThreadPoolExecutor(4) as hilos:
        vez = list(hilos.map(lambda _: pagar(asistente, datos, 80000, llave=llave), range(4)))
    assert sorted(r.status_code for r in vez) == [200, 200, 200, 201]
    assert len({r.json()["id"] for r in vez}) == 1
    # Con llaves distintas, la referencia repetida deja pasar solo una.
    with ThreadPoolExecutor(4) as hilos:
        vez = list(
            hilos.map(
                lambda _: pagar(asistente, datos, 100, forma="tarjeta", referencia="V-1"), range(4)
            )
        )
    assert sorted(r.status_code for r in vez) == [201, 409, 409, 409]
    assert cuantos(admin, datos, "pagos") == 2
    assert leer(asistente, cargo)["saldo_centavos"] == 0


def test_la_misma_llave_a_la_vez_en_dos_pacientes_registra_uno(asistente, admin, datos):
    vecino = datos | {"paciente": otro_paciente(admin, datos)}
    llave = str(uuid.uuid4())
    with ThreadPoolExecutor(2) as hilos:
        vez = list(hilos.map(lambda d: pagar(asistente, d, 100, llave=llave), (datos, vecino)))
    assert sorted(r.status_code for r in vez) == [201, 409]
    assert cuantos(admin, datos, "pagos") == 1


def test_pagos_simultaneos_no_exceden_la_linea(asistente, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(100000))
    destino = [{"linea_id": cargo["lineas"][0]["id"], "monto_centavos": 60000}]
    with ThreadPoolExecutor(3) as hilos:
        vez = list(
            hilos.map(lambda _: pagar(asistente, datos, 60000, aplicaciones=destino), range(3))
        )
    assert sorted(r.status_code for r in vez) == [201, 422, 422]
    assert saldos(asistente, cargo) == [40000]


def test_referencia_de_pago_revertido_se_puede_reusar(asistente, datos):
    pago = pago_ok(asistente, datos, 100, forma="transferencia", referencia="TRF-9")
    assert revertir_pago(asistente, pago["id"]).status_code == 201
    pago_ok(asistente, datos, 100, forma="transferencia", referencia="TRF-9")
    rechazo(
        pagar(asistente, datos, 100, forma="transferencia", referencia="TRF-9"),
        409, "pago_duplicado",
    )  # fmt: skip


# --- Reparto de la aseguradora ------------------------------------------------------------------


def tramite(admin, datos, caso, cargo, **cambios):
    """El trámite autorizado del caso de referencia (R1); lo crea QRX-021."""
    valores = {
        "modalidad": "pago_directo", "estado": "autorizado", "autorizado_centavos": 4500000, "deducible_centavos": 1500000,
        "coaseguro_centavos": 300000, "aseguradora_paga_centavos": 2700000,
        "paciente_paga_centavos": 1800000,
    } | cambios  # fmt: skip
    with admin.begin() as c:
        return insertar(
            c, "tramites", consultorio_id=datos["consultorio"], paciente_id=datos["paciente"],
            caso_id=caso, aseguradora="AXA Ficticia", cargo_id=uuid.UUID(cargo["id"]), **valores,
        )  # fmt: skip


def repartir(cliente, cargo):
    return cliente.post(f"/api/cargos/{cargo['id']}/reparto")


def test_reparto_reescribe_las_lineas_del_cargo(asistente, admin, datos, caso):
    # T1
    cargo = cargo_ok(asistente, datos, caso, linea(4500000, responsable="aseguradora"))
    tramite(admin, datos, caso, cargo)
    respuesta = repartir(asistente, cargo)
    assert respuesta.status_code == 200, respuesta.text
    actual = respuesta.json()
    assert [x["cantidad"] * x["precio_centavos"] for x in actual["lineas"]] == [
        4500000, -4500000, 2700000, 1500000, 300000,
    ]  # fmt: skip
    assert [x["saldo_centavos"] for x in actual["lineas"]] == [0, 0, 2700000, 1500000, 300000]
    assert [(x["componente"], x["responsable"]) for x in actual["lineas"][2:]] == [
        ("aseguradora", "aseguradora"), ("deducible", "paciente"), ("coaseguro", "paciente"),
    ]  # fmt: skip
    assert actual["total_centavos"] == 4500000
    por = {s["responsable"]: s["saldo_centavos"] for s in actual["por_responsable"]}
    assert por == {"aseguradora": 2700000, "paciente": 1800000}
    assert "reparto.aplicado" in acciones(admin, datos)

    # T3
    aseguradora = {"pagador": "aseguradora", "forma": "transferencia"}
    pago_ok(asistente, datos, 2700000, referencia="AXA-FICTICIA-001", **aseguradora)
    assert saldos(asistente, cargo) == [0, 0, 0, 1500000, 300000]
    original = [{"linea_id": cargo["lineas"][0]["id"], "monto_centavos": 2700000}]
    rechazo(
        pagar(asistente, datos, 2700000, referencia="AXA-2", aplicaciones=original, **aseguradora),
        422, "linea_no_vigente",
    )  # fmt: skip
    # T4
    destinos = [
        {"linea_id": actual["lineas"][3]["id"], "monto_centavos": 1500000},
        {"linea_id": actual["lineas"][4]["id"], "monto_centavos": 300000},
    ]
    rechazo(
        pagar(asistente, datos, 1800000, referencia="AXA-3", aplicaciones=destinos, **aseguradora),
        422, "pagador_no_coincide",
    )  # fmt: skip
    # T5
    pago_ok(asistente, datos, 1800000, forma="transferencia", referencia="TRF-FICTICIA-002")
    assert saldos(asistente, cargo) == [0, 0, 0, 0, 0]
    assert leer(asistente, cargo)["saldo_centavos"] == 0
    assert a_favor(asistente, datos) == 0


def test_reparto_vuelve_a_aplicar_el_anticipo(asistente, admin, datos, caso):
    # T6
    anticipo = pago_ok(asistente, datos, 500000)
    cargo = cargo_ok(
        asistente, datos, caso, linea(4500000, responsable="aseguradora"), linea(500000)
    )
    assert cargo["saldo_centavos"] == 4500000
    tramite(admin, datos, caso, cargo, paciente_paga_centavos=2300000)
    actual = repartir(asistente, cargo).json()
    vigentes = [(x["componente"], x["saldo_centavos"]) for x in actual["lineas"] if x["vigente"]]
    assert vigentes == [
        ("aseguradora", 2700000), ("deducible", 1000000), ("coaseguro", 300000),
        ("no_cubierto", 500000),
    ]  # fmt: skip
    assert a_favor(asistente, datos) == 0
    (pago,) = cuenta(asistente, datos)["pagos"]
    assert (pago["id"], pago["monto_centavos"]) == (anticipo["id"], 500000)


def test_reparto_con_deducible_mayor_que_lo_autorizado(asistente, admin, datos, caso):
    # R6: el deducible capturado (1500000) no puede exceder lo autorizado.
    cargo = cargo_ok(asistente, datos, caso, linea(1200000))
    tramite(
        admin, datos, caso, cargo, autorizado_centavos=1000000, coaseguro_centavos=0,
        aseguradora_paga_centavos=0, paciente_paga_centavos=1200000,
    )  # fmt: skip
    vigentes = [x for x in repartir(asistente, cargo).json()["lineas"] if x["vigente"]]
    assert [(x["componente"], x["precio_centavos"]) for x in vigentes] == [
        ("deducible", 1000000), ("no_cubierto", 200000),
    ]  # fmt: skip


def test_reparto_aplicado_dos_veces_no_cambia_nada(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(4500000, responsable="aseguradora"))
    tramite(admin, datos, caso, cargo)
    primero = repartir(asistente, cargo).json()
    antes = foto(admin, datos)
    segundo = repartir(asistente, cargo)
    assert (segundo.status_code, segundo.json()) == (200, primero)
    # Aunque la aseguradora ya haya pagado, repetirlo no rechaza ni mueve nada.
    pago_ok(
        asistente, datos, 2700000, pagador="aseguradora", forma="transferencia", referencia="AXA-1"
    )
    assert repartir(asistente, cargo).status_code == 200
    assert foto(admin, datos)["lineas_cargo"] == antes["lineas_cargo"]


def test_reparto_con_pago_de_aseguradora_previo_se_rechaza(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(4500000, responsable="aseguradora"))
    pago_ok(
        asistente, datos, 100000, pagador="aseguradora", forma="transferencia", referencia="AXA-1"
    )
    tramite(admin, datos, caso, cargo)
    antes = foto(admin, datos)
    rechazo(repartir(asistente, cargo), 409, "pago_de_aseguradora_previo")
    assert foto(admin, datos) == antes


@pytest.mark.parametrize(
    "cambios",
    [
        {"estado": "en_revision"},
        {"aseguradora_paga_centavos": None},
        {"paciente_paga_centavos": 1800001},
        {"autorizado_centavos": 4600000},
        {"coaseguro_centavos": 300001},
    ],
)
def test_reparto_sin_tramite_que_cuadre_se_rechaza(asistente, admin, datos, caso, cambios):
    cargo = cargo_ok(asistente, datos, caso, linea(4500000, responsable="aseguradora"))
    rechazo(repartir(asistente, cargo), 409, "condicion_no_cumplida")
    tramite(admin, datos, caso, cargo, **cambios)
    antes = foto(admin, datos)
    rechazo(repartir(asistente, cargo), 409, "condicion_no_cumplida")
    assert foto(admin, datos) == antes


# --- Seguridad ----------------------------------------------------------------------------------


def test_cobros_de_otro_consultorio_responden_404(asistente, app_real, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    pago = pago_ok(asistente, datos, 100)
    ajenos = crear_consultorio(admin)
    intruso = _entrar(app_real, ajenos, "asistente")
    antes = foto(admin, datos)
    una = cargo["lineas"][0]["id"]
    destino = {"aplicaciones": [{"linea_id": una, "monto_centavos": 1}]}
    respuestas = [
        intruso.get(f"/api/cargos/{cargo['id']}"),
        intruso.get(f"/api/pacientes/{datos['paciente']}/estado-cuenta"),
        intruso.post(f"/api/cargos/{cargo['id']}/lineas", json=linea(1)),
        intruso.post(f"/api/cargos/{cargo['id']}/reparto"),
        revertir_linea(intruso, una),
        revertir_pago(intruso, pago["id"]),
        intruso.post(f"/api/pagos/{pago['id']}/aplicaciones", json=destino),
        pagar(intruso, datos, 100),
        cobrar(intruso, datos, caso, linea(1)),
        cobrar(intruso, ajenos, caso, linea(1)),
        pagar(intruso, ajenos, 100, aplicaciones=destino["aplicaciones"]),
        pagar(intruso, ajenos, 100, comprobante_documento_id=str(uuid.uuid4())),
    ]
    assert [r.status_code for r in respuestas] == [404] * len(respuestas)
    assert foto(admin, datos) == antes
    assert cuantos(admin, ajenos, "pagos") == cuantos(admin, ajenos, "cargos") == 0


def test_pago_no_se_aplica_a_linea_de_otro_paciente(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    vecino = datos | {"paciente": otro_paciente(admin, datos)}
    destino = [{"linea_id": cargo["lineas"][0]["id"], "monto_centavos": 100}]
    antes = foto(admin, datos)
    rechazo(pagar(asistente, vecino, 100, aplicaciones=destino), 422, "linea_de_otro_paciente")
    assert foto(admin, datos) == antes
    suyo = pago_ok(asistente, vecino, 100)
    respuesta = asistente.post(
        f"/api/pagos/{suyo['id']}/aplicaciones", json={"aplicaciones": destino}
    )
    rechazo(respuesta, 422, "linea_de_otro_paciente")


def test_logs_de_cobros_no_llevan_montos_ni_referencias(asistente, datos, caso, caplog):
    with caplog.at_level(logging.DEBUG):
        cargo_ok(asistente, datos, caso, linea(7654321, concepto="Concepto-Privado"))
        cobro = {"forma": "transferencia", "referencia": "REF-PRIVADA"}
        pago = pago_ok(asistente, datos, 1234567, **cobro)
        assert pagar(asistente, datos, 1234567, **cobro).status_code == 409
        assert pagar(asistente, datos, "1234567", **cobro).status_code == 422
        revertir_pago(asistente, pago["id"], motivo="Motivo-Privado")
    for secreto in ("7654321", "1234567", "Privad", "PRIVADA", "Paciente Ficticia"):
        assert secreto not in caplog.text


def test_peticion_con_demasiadas_lineas_se_rechaza(asistente, admin, datos, caso):
    antes = foto(admin, datos)
    assert cobrar(asistente, datos, caso, *[linea(1)] * 101).status_code == 422
    destinos = [{"linea_id": str(uuid.uuid4()), "monto_centavos": 1}] * 101
    assert pagar(asistente, datos, 101, aplicaciones=destinos).status_code == 422
    assert foto(admin, datos) == antes
    assert len(cargo_ok(asistente, datos, caso, *[linea(1)] * 100)["lineas"]) == 100


def test_solo_la_asistente_revierte(asistente, medico, admin, datos, caso):
    # Matriz de la spec 001: el médico lee y crea; corregir (editar) es de la asistente.
    cargo = cargo_ok(medico, datos, caso, linea(80000), linea(100))
    pago = pago_ok(medico, datos, 80000)
    antes = foto(admin, datos)
    assert revertir_pago(medico, pago["id"]).status_code == 403
    assert revertir_linea(medico, cargo["lineas"][1]["id"]).status_code == 403
    assert repartir(medico, cargo).status_code == 403
    assert foto(admin, datos) == antes
    assert revertir_pago(asistente, pago["id"]).status_code == 201


def test_sin_sesion_no_hay_cobros(app_real, datos, caso):
    nadie = cliente_de(app_real)
    assert pagar(nadie, datos, 100).status_code == 401
    assert cobrar(nadie, datos, caso, linea(100)).status_code == 401
    assert nadie.get(f"/api/pacientes/{datos['paciente']}/estado-cuenta").status_code == 401


def test_estado_de_cuenta_ofrece_que_se_puede_cobrar(asistente, admin, datos, caso):
    consulta = nueva_consulta(admin, datos)
    descartada = nueva_consulta(admin, datos)
    cambiar(admin, "UPDATE consultas SET estado = 'descartada' WHERE id = :i", i=descartada)
    cargo_ok(asistente, datos, caso, linea(100))
    estado = cuenta(asistente, datos)
    assert estado["paciente"] == {"id": str(datos["paciente"]), "nombre": "Paciente Ficticia"}
    origenes = {o["id"]: (o["tipo"], o["titulo"], o["cobrado"]) for o in estado["origenes"]}
    assert origenes == {
        str(consulta): ("consulta", "Consulta", False),
        str(caso): ("cirugia", "Colecistectomía ficticia", True),
    }


def test_cobros_quedan_en_bitacora_sin_montos(asistente, admin, datos, caso):
    cargo_ok(asistente, datos, caso, linea(80000))
    pago_ok(asistente, datos, 80000)
    assert {"cargo.creado", "pago.registrado"} <= set(acciones(admin, datos))
    con_datos = uno(
        admin,
        "SELECT count(*) FROM bitacora WHERE consultorio_id = :c AND datos::text LIKE '%80000%'",
        c=datos["consultorio"],
    )
    assert con_datos == 0


def test_el_comprobante_debe_ser_del_mismo_paciente(asistente, admin, datos):
    def documento(paciente):
        with admin.begin() as c:
            archivo = insertar(
                c, "archivos", consultorio_id=datos["consultorio"], clave_almacen=uuid.uuid4().hex,
                tamano_bytes=1, tipo_detectado="application/pdf", sha256="0" * 64,
            )  # fmt: skip
            return insertar(
                c, "documentos", consultorio_id=datos["consultorio"], paciente_id=paciente,
                archivo_id=archivo, tipo="otro", direccion="recibido",
                canal="consultorio",
            )  # fmt: skip

    ajeno = documento(otro_paciente(admin, datos))
    assert pagar(asistente, datos, 100, comprobante_documento_id=str(ajeno)).status_code == 404
    propio = str(documento(datos["paciente"]))
    pago = pago_ok(asistente, datos, 100, comprobante_documento_id=propio)
    assert pago["comprobante_documento_id"] == propio


def test_libro_ocupado_responde_503_sin_registrar(asistente, admin, datos, monkeypatch):
    monkeypatch.setattr(libro, "ESPERA_CANDADO", "100ms")
    with admin.begin() as c:
        c.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": libro.candado_del_libro(datos["paciente"])},
        )
        rechazo(pagar(asistente, datos, 100), 503, "ocupado")
    assert cuantos(admin, datos, "pagos") == 0
    pago_ok(asistente, datos, 100)


def test_pago_espera_a_que_termine_el_cierre_de_caja(asistente, admin, datos, monkeypatch):
    """QRX-023 cierra con el mismo candado en exclusivo: mientras tanto no entra ningún pago."""
    monkeypatch.setattr(libro, "ESPERA_CANDADO", "100ms")
    hoy = datetime.now(ZoneInfo("America/Mexico_City")).date()
    with admin.begin() as c:
        c.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": libro.candado_de_caja(datos["consultorio"], hoy)},
        )
        rechazo(pagar(asistente, datos, 100), 503, "ocupado")
    assert cuantos(admin, datos, "pagos") == 0


def test_reintentos_que_esperan_el_candado_no_duplican(asistente, admin, datos, caso):
    """Las dos peticiones ya pasaron la primera búsqueda de la llave cuando se libera el libro."""
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    pago = pago_ok(asistente, datos, 80000)
    cuerpo = {
        "paciente_id": str(datos["paciente"]), "origen_tipo": "cirugia", "origen_id": str(caso),
        "lineas": [linea(500)],
    }  # fmt: skip
    for ruta, contenido in (
        ("/api/cargos", cuerpo),
        (f"/api/cargos/{cargo['id']}/lineas", linea(700)),
        (f"/api/pagos/{pago['id']}/revertir", {"motivo": "Se capturó mal"}),
    ):
        llave = {"Idempotency-Key": str(uuid.uuid4())}
        with ThreadPoolExecutor(2) as hilos:
            with admin.begin() as c:
                c.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                    {"k": libro.candado_del_libro(datos["paciente"])},
                )
                vez = [
                    hilos.submit(asistente.post, ruta, json=contenido, headers=llave)
                    for _ in range(2)
                ]
                esperar_candados(admin, 2)
            assert sorted(v.result().status_code for v in vez) == [200, 201]
    assert cuantos(admin, datos, "cargos") == 2
    assert cuantos(admin, datos, "lineas_cargo") == 3
    assert cuantos(admin, datos, "pagos") == 2


def esperar_candados(admin, cuantas) -> None:
    for _ in range(100):
        esperando = uno(
            admin, "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
        )
        if esperando >= cuantas:
            return
        time.sleep(0.02)
    raise AssertionError("las peticiones no llegaron al candado")


def test_el_saldo_a_favor_de_la_aseguradora_no_paga_lo_del_paciente(asistente, admin, datos, caso):
    seguro = {"pagador": "aseguradora", "forma": "transferencia", "referencia": "AXA-9"}
    pago_ok(asistente, datos, 1000, **seguro)
    cargo = cargo_ok(asistente, datos, caso, linea(4500000))
    assert cargo["saldo_centavos"] == 4500000
    tramite(admin, datos, caso, cargo)
    assert repartir(asistente, cargo).json()["saldo_centavos"] == 4500000
    assert a_favor(asistente, datos, "aseguradora") == 1000


def test_reintento_de_pago_que_espera_el_candado_no_duplica(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    llave = str(uuid.uuid4())
    with ThreadPoolExecutor(2) as hilos:
        with admin.begin() as c:
            c.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": libro.candado_del_libro(datos["paciente"])},
            )
            vez = [hilos.submit(pagar, asistente, datos, 50000, llave=llave) for _ in range(2)]
            esperar_candados(admin, 2)
        respuestas = [v.result() for v in vez]
    assert sorted(r.status_code for r in respuestas) == [200, 201]
    assert respuestas[0].json()["id"] == respuestas[1].json()["id"]
    assert cuantos(admin, datos, "pagos") == 1
    assert saldos(asistente, cargo) == [30000]


def test_reparto_de_reembolso_no_mueve_el_libro(asistente, admin, datos, caso):
    # La aseguradora le paga al paciente: la deuda con el consultorio sigue siendo del paciente.
    cargo = cargo_ok(asistente, datos, caso, linea(4500000))
    tramite(admin, datos, caso, cargo, modalidad="reembolso")
    antes = foto(admin, datos)
    rechazo(repartir(asistente, cargo), 409, "condicion_no_cumplida")
    assert foto(admin, datos) == antes
    por = {s["responsable"]: s["saldo_centavos"] for s in leer(asistente, cargo)["por_responsable"]}
    assert por == {"paciente": 4500000, "aseguradora": 0}


def test_texto_con_nul_se_rechaza(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(100))
    pago = pago_ok(asistente, datos, 100)
    antes = foto(admin, datos)
    respuestas = [
        pagar(asistente, datos, 100, referencia="TRF\x001"),
        cobrar(asistente, datos, caso, linea(100, concepto="Con\x00cepto")),
        cobrar(asistente, datos, caso, linea(100, descripcion_interna="No\x00ta")),
        revertir_pago(asistente, pago["id"], motivo="Mo\x00tivo"),
        revertir_linea(asistente, cargo["lineas"][0]["id"], motivo="Mo\x00tivo"),
    ]
    assert [r.status_code for r in respuestas] == [422] * len(respuestas)
    assert foto(admin, datos) == antes


def test_reversas_simultaneas_del_mismo_pago_registran_una(asistente, admin, datos, caso):
    cargo = cargo_ok(asistente, datos, caso, linea(80000))
    pago = pago_ok(asistente, datos, 80000)
    with ThreadPoolExecutor(4) as hilos:
        vez = list(hilos.map(lambda _: revertir_pago(asistente, pago["id"]), range(4)))
    assert sorted(r.status_code for r in vez) == [201, 409, 409, 409]
    assert cuantos(admin, datos, "pagos") == 2
    assert saldos(asistente, cargo) == [80000]


def test_la_cuenta_espera_a_que_termine_un_movimiento(asistente, admin, datos, monkeypatch):
    """Leer a la mitad de un reverso mostraría un saldo a favor que no existe."""
    monkeypatch.setattr(libro, "ESPERA_CANDADO", "100ms")
    ruta = f"/api/pacientes/{datos['paciente']}/estado-cuenta"
    with admin.begin() as c:
        c.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": libro.candado_del_libro(datos["paciente"])},
        )
        rechazo(asistente.get(ruta), 503, "ocupado")
    assert asistente.get(ruta).status_code == 200
