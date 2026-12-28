"""Caja y corte diario (QRX-023, spec 003 §K). Montos ficticios en centavos; C1 a C7 son la tabla."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.services import caja, libro
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    cliente_de,
    crear_consultorio,
    datos,
    insertar,
    motor_app,
    uno,
)
from app.tests.test_libro import (  # noqa: F401
    _entrar,
    acciones,
    asistente,
    esperar_candados,
    medico,
    pagar,
    pago_ok,
    rechazo,
    revertir_pago,
)

# ruff: noqa: F811

DIA_D = {"efectivo": 280000, "tarjeta": 150000, "transferencia": 4500000, "cheque": 0}
CERO = dict.fromkeys(DIA_D, 0)


def corte(cliente, fecha=None) -> dict:
    respuesta = cliente.get("/api/caja/corte", params={"fecha": str(fecha)} if fecha else {})
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def hoy(cliente) -> date:
    """El día lo dice el servidor: una prueba puede cruzar la medianoche."""
    return date.fromisoformat(corte(cliente)["hoy"])


def abrir(cliente, fondo, fecha=None):
    """Sin `fecha` manda el día que ve la pantalla, como la web."""
    visto = fecha or cliente.get("/api/caja/corte").json().get("hoy", "2026-01-01")
    cuerpo = {"fondo_centavos": fondo, "fecha": str(visto)}
    return cliente.post("/api/caja/apertura", json=cuerpo)


def cerrar(cliente, contado, fecha=None, **extra):
    filas = [{"forma": f, "contado_centavos": m} for f, m in contado.items()]
    return cliente.post(
        "/api/caja/corte",
        json={"fecha": str(fecha or hoy(cliente)), "contado": filas} | extra,
    )


def valores(cuerpo, campo) -> dict:
    return {f["forma"]: f[f"{campo}_centavos"] for f in cuerpo["formas"]}


def dia_d(cliente, datos):
    """El día D de la spec: fondo 200000 y seis movimientos."""
    assert abrir(cliente, 200000).status_code == 201
    pago_ok(cliente, datos, 80000)
    segundo = pago_ok(cliente, datos, 80000)
    pago_ok(cliente, datos, 150000, forma="tarjeta", referencia="V-1")
    pago_ok(
        cliente, datos, 2700000, forma="transferencia", referencia="AXA-1", pagador="aseguradora"
    )
    pago_ok(cliente, datos, 1800000, forma="transferencia", referencia="TRF-1")
    assert revertir_pago(cliente, segundo["id"]).status_code == 201


def ayer_con(admin, datos, ayer, *montos, fondo=None):
    """Un día pasado: la API solo registra en el de hoy."""
    base = {"consultorio_id": datos["consultorio"]}
    with admin.begin() as c:
        if fondo is not None:
            insertar(
                c, "cajas_aperturas", fecha=ayer, fondo_centavos=fondo,
                abierta_por=datos["asistente"], **base,
            )  # fmt: skip
        return [
            insertar(
                c, "pagos", paciente_id=datos["paciente"], pagador="paciente", forma="efectivo",
                monto_centavos=m, fecha_caja=ayer, recibido_por=datos["asistente"], **base,
            )
            for m in montos
        ]  # fmt: skip


def cuantas(admin, datos, tabla) -> int:
    return uno(
        admin, f"SELECT count(*) FROM {tabla} WHERE consultorio_id = :c", c=datos["consultorio"]
    )


# --- Apertura -----------------------------------------------------------------------------------


def test_apertura_registra_fondo_una_vez(asistente, admin, datos):
    antes = corte(asistente)
    assert (antes["fondo_centavos"], antes["abierta_en"]) == (0, None)
    hecha = abrir(asistente, 200000)
    assert hecha.status_code == 201
    cuerpo = hecha.json()
    assert (cuerpo["fondo_centavos"], cuerpo["fecha"]) == (200000, cuerpo["hoy"])
    assert cuerpo["abierta_en"] and cuerpo["abierta_por_nombre"]
    assert uno(admin, "SELECT abierta_por FROM cajas_aperturas WHERE consultorio_id = :c",
               c=datos["consultorio"]) == datos["asistente"]  # fmt: skip
    rechazo(abrir(asistente, 1), 409, "caja_ya_abierta")
    assert corte(asistente)["fondo_centavos"] == 200000
    assert acciones(admin, datos).count("caja.abierta") == 1


def test_abrir_con_fondo_cero_no_es_lo_mismo_que_no_abrir(asistente):
    assert abrir(asistente, 0).status_code == 201
    assert corte(asistente)["abierta_en"] is not None
    rechazo(abrir(asistente, 100), 409, "caja_ya_abierta")


@pytest.mark.parametrize("fondo", [-1, 1.5, "100", True, None, 100_000_000_001])
def test_fondo_invalido_se_rechaza(asistente, admin, datos, fondo):
    assert abrir(asistente, fondo).status_code == 422
    assert cuantas(admin, datos, "cajas_aperturas") == 0


def test_no_se_abre_un_dia_cerrado(asistente, admin, datos):
    assert cerrar(asistente, CERO).status_code == 201
    rechazo(abrir(asistente, 100000), 409, "corte_cerrado")
    assert cuantas(admin, datos, "cajas_aperturas") == 0
    assert valores(corte(asistente), "esperado") == CERO


# --- Esperado -----------------------------------------------------------------------------------


def test_corte_cuadra_por_forma_de_pago(asistente, admin, datos):
    # C1
    dia_d(asistente, datos)
    abierto = corte(asistente)
    assert valores(abierto, "esperado") == DIA_D
    assert set(valores(abierto, "contado").values()) == {None}
    respuesta = cerrar(asistente, DIA_D)
    assert respuesta.status_code == 201, respuesta.text
    cerrado = respuesta.json()
    assert valores(cerrado, "esperado") == valores(cerrado, "contado") == DIA_D
    assert valores(cerrado, "diferencia") == CERO
    assert cerrado["cerrado_por"] == str(datos["asistente"])
    assert cerrado["cerrado_por_nombre"] and cerrado["cerrado_en"]
    assert corte(asistente) == cerrado
    assert "corte.cerrado" in acciones(admin, datos)


def test_dia_con_fondo_y_sin_movimientos(asistente):
    # C5
    abrir(asistente, 150000)
    assert valores(corte(asistente), "esperado") == CERO | {"efectivo": 150000}


def test_corte_de_dia_sin_movimientos_es_cero(asistente):
    dia = hoy(asistente)
    for fecha in (None, dia, dia - timedelta(days=400)):
        vacio = corte(asistente, fecha)
        assert valores(vacio, "esperado") == CERO
        assert (vacio["movimientos"], vacio["cerrado_en"]) == ([], None)
    futura = dia + timedelta(days=2)
    respuesta = asistente.get("/api/caja/corte", params={"fecha": str(futura)})
    rechazo(respuesta, 422, "fecha_futura")
    rechazo(cerrar(asistente, CERO, futura), 422, "fecha_futura")


def test_corte_lista_quien_cobro_cada_movimiento(asistente, medico, admin, datos):
    primero = pago_ok(asistente, datos, 80000)
    segundo = pago_ok(medico, datos, 500, forma="tarjeta", referencia="V-1")
    reverso = revertir_pago(asistente, primero["id"], motivo="Se cobró de más").json()
    filas = corte(medico)["movimientos"]
    assert [(m["id"], m["forma"], m["monto_centavos"], m["recibido_por"]) for m in filas] == [
        (primero["id"], "efectivo", 80000, str(datos["asistente"])),
        (segundo["id"], "tarjeta", 500, str(datos["medico"])),
        (reverso["id"], "efectivo", -80000, str(datos["asistente"])),
    ]
    assert filas[2]["motivo"] == "Se cobró de más"
    assert all(m["recibido_en"] and m["recibido_por_nombre"] for m in filas)
    assert {m["paciente_nombre"] for m in filas} == {"Paciente Ficticia"}


# --- Cierre -------------------------------------------------------------------------------------


def test_diferencia_se_reporta_en_centavos(asistente, admin, datos):
    # C2, y C3 en un día pasado con los mismos movimientos.
    dia_d(asistente, datos)
    contado = DIA_D | {"efectivo": 275000}
    c2 = cerrar(asistente, contado, nota="Faltó cambio").json()
    assert valores(c2, "diferencia") == CERO | {"efectivo": -5000}
    assert c2["nota"] == "Faltó cambio"

    ayer = hoy(asistente) - timedelta(days=1)
    ayer_con(admin, datos, ayer, 80000, fondo=200000)
    with admin.begin() as c:
        insertar(
            c, "pagos", consultorio_id=datos["consultorio"], paciente_id=datos["paciente"],
            pagador="paciente", forma="transferencia", monto_centavos=4500000, fecha_caja=ayer,
            recibido_por=datos["asistente"], referencia="T-9", referencia_norm="T-9",
        )  # fmt: skip
    contado = {"efectivo": 281000, "tarjeta": 0, "transferencia": 4400000, "cheque": 0}
    c3 = cerrar(asistente, contado, ayer, nota="Falta un depósito").json()
    assert valores(c3, "diferencia") == {
        "efectivo": 1000, "tarjeta": 0, "transferencia": -100000, "cheque": 0,
    }  # fmt: skip


def test_diferencia_exige_nota(asistente, admin, datos):
    pago_ok(asistente, datos, 80000)
    # Se compensan entre sí: la suma es cero, pero dos formas no cuadran.
    contado = CERO | {"efectivo": 79000, "tarjeta": 1000}
    rechazo(cerrar(asistente, contado), 422, "falta_nota")
    for nota in ("", "   ", "a\x00b", "x" * 501):
        assert cerrar(asistente, contado, nota=nota).status_code == 422
    assert cuantas(admin, datos, "cortes") == cuantas(admin, datos, "cortes_formas") == 0
    assert cerrar(asistente, contado, nota="Se cobró con tarjeta").status_code == 201


def test_corte_cerrado_no_se_modifica(asistente, motor_app, admin, datos):
    # C7
    dia_d(asistente, datos)
    contado = DIA_D | {"efectivo": 275000}
    original = cerrar(asistente, contado, nota="Faltó cambio").json()
    rechazo(cerrar(asistente, DIA_D), 409, "corte_cerrado")
    for metodo in ("PUT", "PATCH", "DELETE"):
        assert asistente.request(metodo, "/api/caja/corte", json={}).status_code == 405
    for tabla in ("cortes", "cortes_formas", "cajas_aperturas"):
        for orden in (f"UPDATE {tabla} SET id = id", f"DELETE FROM {tabla}"):
            with pytest.raises(DBAPIError, match="permission denied"), motor_app.begin() as c:
                c.execute(text(orden))
    # C6 desde la caja: tampoco entra dinero.
    rechazo(pagar(asistente, datos, 100), 409, "corte_cerrado")
    assert corte(asistente) == original


def test_reverso_no_cambia_un_corte_cerrado(asistente, admin, datos):
    # C4
    dia = hoy(asistente)
    ayer = dia - timedelta(days=1)
    (pago,) = ayer_con(admin, datos, ayer, 80000, fondo=100000)
    primero = cerrar(asistente, CERO | {"efectivo": 180000}, ayer)
    assert primero.status_code == 201, primero.text
    assert valores(primero.json(), "diferencia") == CERO
    abrir(asistente, 100000)
    assert revertir_pago(asistente, pago).status_code == 201
    pago_ok(asistente, datos, 35000)
    assert valores(corte(asistente, dia), "esperado")["efectivo"] == 55000
    # Lo único que cambia al leerlo otra vez sería la fecha de hoy.
    assert corte(asistente, ayer) | {"hoy": ""} == primero.json() | {"hoy": ""}


def test_esperado_negativo_no_se_recorta(asistente, admin, datos):
    ayer = hoy(asistente) - timedelta(days=1)
    (pago,) = ayer_con(admin, datos, ayer, 80000)
    revertir_pago(asistente, pago)
    assert valores(corte(asistente), "esperado")["efectivo"] == -80000
    rechazo(cerrar(asistente, CERO), 422, "falta_nota")
    cuerpo = cerrar(asistente, CERO, nota="Se devolvió con el efectivo de ayer").json()
    assert valores(cuerpo, "diferencia")["efectivo"] == 80000


def test_corte_cerrado_coincide_con_el_libro(asistente, admin, datos):
    dia_d(asistente, datos)
    cerrar(asistente, DIA_D)
    with admin.connect() as c:
        filas = c.execute(
            text(
                "SELECT f.forma, f.esperado_centavos, (SELECT coalesce(sum(p.monto_centavos), 0) "
                "FROM pagos p WHERE p.consultorio_id = k.consultorio_id AND p.fecha_caja = k.fecha "
                "AND p.forma = f.forma) + CASE WHEN f.forma = 'efectivo' THEN "
                "coalesce((SELECT fondo_centavos FROM cajas_aperturas a WHERE a.fecha = k.fecha "
                "AND a.consultorio_id = k.consultorio_id), 0) ELSE 0 END AS recalculado "
                "FROM cortes k JOIN cortes_formas f ON f.corte_id = k.id "
                "WHERE k.consultorio_id = :c"
            ),
            {"c": datos["consultorio"]},
        ).all()
    assert {f.forma: f.esperado_centavos for f in filas} == DIA_D
    assert all(f.esperado_centavos == f.recalculado for f in filas)


@pytest.mark.parametrize(
    "contado",
    [
        [],
        [("efectivo", 0), ("tarjeta", 0), ("transferencia", 0)],
        [("efectivo", 0), ("efectivo", 0), ("tarjeta", 0), ("cheque", 0)],
        [("efectivo", 0), ("tarjeta", 0), ("transferencia", 0), ("cheque", 0), ("cheque", 0)],
        [("efectivo", -1), ("tarjeta", 0), ("transferencia", 0), ("cheque", 0)],
        [("efectivo", 1.5), ("tarjeta", 0), ("transferencia", 0), ("cheque", 0)],
        [("vales", 0), ("tarjeta", 0), ("transferencia", 0), ("cheque", 0)],
    ],
)
def test_contado_exige_cada_forma_una_vez(asistente, admin, datos, contado):
    cuerpo = {
        "fecha": str(hoy(asistente)), "nota": "x",
        "contado": [{"forma": f, "contado_centavos": m} for f, m in contado],
    }  # fmt: skip
    assert asistente.post("/api/caja/corte", json=cuerpo).status_code == 422
    assert cuantas(admin, datos, "cortes") == 0


def test_no_se_cierra_con_movimientos_que_no_se_vieron(asistente, admin, datos):
    visto = corte(asistente)["version"]
    pago_ok(asistente, datos, 80000)
    rechazo(cerrar(asistente, CERO, nota="x", version=visto), 409, "corte_cambio")
    visto = corte(asistente)["version"]
    abrir(asistente, 0)
    rechazo(cerrar(asistente, CERO, nota="x", version=visto), 409, "corte_cambio")
    assert cuantas(admin, datos, "cortes") == 0
    visto = corte(asistente)["version"]
    contado = CERO | {"efectivo": 80000}
    assert cerrar(asistente, contado, version=visto).status_code == 201


# --- Al mismo tiempo ----------------------------------------------------------------------------


def test_dos_cierres_simultaneos_registran_uno(asistente, admin, datos):
    dia = hoy(asistente)
    with ThreadPoolExecutor(3) as hilos:
        vez = list(hilos.map(lambda _: cerrar(asistente, CERO, dia), range(3)))
    assert sorted(r.status_code for r in vez) == [201, 409, 409]
    assert cuantas(admin, datos, "cortes_formas") == 4


def test_dos_aperturas_simultaneas_registran_una(asistente, admin, datos):
    with ThreadPoolExecutor(3) as hilos:
        vez = list(hilos.map(lambda n: abrir(asistente, n), (100, 200, 300)))
    assert sorted(r.status_code for r in vez) == [201, 409, 409]
    assert cuantas(admin, datos, "cajas_aperturas") == 1


def test_un_pago_no_entra_mientras_se_cierra(asistente, admin, datos):
    """El pago y el cierre esperan juntos; gane quien gane, el acta coincide con los pagos."""
    dia = hoy(asistente)
    with ThreadPoolExecutor(2) as hilos:
        with admin.begin() as c:
            c.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": libro.candado_de_caja(datos["consultorio"], dia)},
            )
            cierre = hilos.submit(cerrar, asistente, CERO, dia, nota="Prueba")
            pago = hilos.submit(pagar, asistente, datos, 80000)
            esperar_candados(admin, 2)
        codigos = (cierre.result().status_code, pago.result().status_code)
    assert codigos in {(201, 409), (201, 201)}
    entro = 80000 if codigos[1] == 201 else 0
    assert valores(corte(asistente, dia), "esperado")["efectivo"] == entro
    assert sum(m["monto_centavos"] for m in corte(asistente, dia)["movimientos"]) == entro


def _a_la_vez(admin, datos, dia, *acciones):
    """Las acciones quedan esperando el candado de caja y se sueltan juntas."""
    with ThreadPoolExecutor(len(acciones)) as hilos:
        with admin.begin() as c:
            c.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": libro.candado_de_caja(datos["consultorio"], dia)},
            )
            vez = [hilos.submit(a) for a in acciones]
            esperar_candados(admin, len(acciones))
        return [v.result().status_code for v in vez]


def test_un_reverso_no_entra_mientras_se_cierra(asistente, admin, datos):
    dia = hoy(asistente)
    pago = pago_ok(asistente, datos, 80000)
    codigos = _a_la_vez(
        admin, datos, dia,
        lambda: cerrar(asistente, CERO, dia, nota="Prueba"),
        lambda: revertir_pago(asistente, pago["id"]),
    )  # fmt: skip
    assert codigos in ([201, 409], [201, 201])
    queda = 0 if codigos[1] == 201 else 80000
    final = corte(asistente, dia)
    assert valores(final, "esperado")["efectivo"] == queda
    assert sum(m["monto_centavos"] for m in final["movimientos"]) == queda


def test_una_apertura_no_entra_mientras_se_cierra(asistente, admin, datos):
    dia = hoy(asistente)
    codigos = _a_la_vez(
        admin, datos, dia,
        lambda: cerrar(asistente, CERO, dia, nota="Prueba"),
        lambda: abrir(asistente, 5000, dia),
    )  # fmt: skip
    assert codigos in ([201, 409], [201, 201])
    fondo = 5000 if codigos[1] == 201 else 0
    final = corte(asistente, dia)
    assert (final["fondo_centavos"], valores(final, "esperado")["efectivo"]) == (fondo, fondo)


def test_el_fondo_no_cae_en_otro_dia_al_cruzar_la_medianoche(asistente, admin, datos):
    """La pantalla manda el día que muestra; si ya cambió, no se registra en el siguiente."""
    dia = hoy(asistente)
    cuerpo = {"fondo_centavos": 5000}
    for otro in (dia - timedelta(days=1), dia + timedelta(days=1)):
        respuesta = asistente.post("/api/caja/apertura", json=cuerpo | {"fecha": str(otro)})
        rechazo(respuesta, 422, "cambio_el_dia")
    assert cuantas(admin, datos, "cajas_aperturas") == 0
    respuesta = asistente.post("/api/caja/apertura", json=cuerpo | {"fecha": str(dia)})
    assert respuesta.status_code == 201


def _en_orden(admin, datos, dia, *acciones):
    """Llegan al candado de caja una tras otra: PostgreSQL las atiende en ese orden."""
    with ThreadPoolExecutor(len(acciones)) as hilos:
        with admin.begin() as c:
            c.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": libro.candado_de_caja(datos["consultorio"], dia)},
            )
            vez = []
            for accion in acciones:
                vez.append(hilos.submit(accion))
                esperar_candados(admin, len(vez))
        return [v.result() for v in vez]


def test_reverso_antes_del_cierre_queda_en_el_acta(asistente, admin, datos):
    dia, pago = hoy(asistente), pago_ok(asistente, datos, 80000)
    reverso, cierre = _en_orden(
        admin, datos, dia,
        lambda: revertir_pago(asistente, pago["id"]),
        lambda: cerrar(asistente, CERO, dia),
    )  # fmt: skip
    assert (reverso.status_code, cierre.status_code) == (201, 201)
    assert valores(cierre.json(), "esperado") == valores(cierre.json(), "diferencia") == CERO
    assert [m["monto_centavos"] for m in cierre.json()["movimientos"]] == [80000, -80000]


def test_reverso_despues_del_cierre_no_entra(asistente, admin, datos):
    dia, pago = hoy(asistente), pago_ok(asistente, datos, 80000)
    cierre, reverso = _en_orden(
        admin, datos, dia,
        lambda: cerrar(asistente, CERO | {"efectivo": 80000}, dia),
        lambda: revertir_pago(asistente, pago["id"]),
    )  # fmt: skip
    assert cierre.status_code == 201
    rechazo(reverso, 409, "corte_cerrado")
    assert corte(asistente, dia) == cierre.json()


def test_apertura_antes_del_cierre_queda_en_el_acta(asistente, admin, datos):
    dia = hoy(asistente)
    apertura, cierre = _en_orden(
        admin, datos, dia,
        lambda: abrir(asistente, 5000, dia),
        lambda: cerrar(asistente, CERO | {"efectivo": 5000}, dia),
    )  # fmt: skip
    assert (apertura.status_code, cierre.status_code) == (201, 201)
    assert valores(cierre.json(), "esperado")["efectivo"] == 5000
    assert valores(cierre.json(), "diferencia") == CERO


def test_apertura_despues_del_cierre_no_entra(asistente, admin, datos):
    dia = hoy(asistente)
    cierre, apertura = _en_orden(
        admin, datos, dia,
        lambda: cerrar(asistente, CERO, dia),
        lambda: abrir(asistente, 5000, dia),
    )  # fmt: skip
    assert cierre.status_code == 201
    rechazo(apertura, 409, "corte_cerrado")
    assert corte(asistente, dia) == cierre.json()


# --- Cambio de día ------------------------------------------------------------------------------


def test_apertura_exige_el_dia_que_se_vio(asistente, admin, datos):
    sin_dia = asistente.post("/api/caja/apertura", json={"fondo_centavos": 5000})
    assert sin_dia.status_code == 422
    nulo = asistente.post("/api/caja/apertura", json={"fondo_centavos": 5000, "fecha": None})
    assert nulo.status_code == 422
    assert cuantas(admin, datos, "cajas_aperturas") == 0


@pytest.mark.parametrize("se_perdio_la_respuesta", [False, True])
def test_fondo_visto_ayer_no_se_guarda_hoy(
    asistente, admin, datos, monkeypatch, se_perdio_la_respuesta
):
    """El reloj del servidor pasa de un día al otro entre leer la caja y registrar el fondo."""
    dia = hoy(asistente)
    ayer = dia - timedelta(days=1)
    monkeypatch.setattr(caja, "hoy", lambda db: ayer)
    visto = corte(asistente)["fecha"]
    assert visto == str(ayer)
    if se_perdio_la_respuesta:
        assert abrir(asistente, 5000, visto).status_code == 201
    monkeypatch.setattr(caja, "hoy", lambda db: dia)
    rechazo(abrir(asistente, 5000, visto), 422, "cambio_el_dia")
    assert corte(asistente)["abierta_en"] is None
    guardado = 5000 if se_perdio_la_respuesta else 0
    assert corte(asistente, ayer)["fondo_centavos"] == guardado


# --- Seguridad ----------------------------------------------------------------------------------


def test_cada_consultorio_tiene_su_caja(asistente, app_real, admin, datos):
    dia_d(asistente, datos)
    ajenos = crear_consultorio(admin)
    vecino = _entrar(app_real, ajenos, "asistente")
    suyo = corte(vecino)
    assert (valores(suyo, "esperado"), suyo["movimientos"], suyo["fondo_centavos"]) == (CERO, [], 0)
    assert abrir(vecino, 5).status_code == 201
    assert cerrar(vecino, CERO | {"efectivo": 5}).status_code == 201
    mio = corte(asistente)
    assert (mio["cerrado_en"], mio["fondo_centavos"]) == (None, 200000)
    pago_ok(asistente, datos, 100)


def test_el_medico_ve_la_caja_pero_no_la_opera(medico, app_real, admin, datos):
    assert corte(medico)["cerrado_en"] is None
    assert abrir(medico, 100).status_code == 403
    assert cerrar(medico, CERO).status_code == 403
    assert cuantas(admin, datos, "cortes") == cuantas(admin, datos, "cajas_aperturas") == 0


def test_el_cliente_no_elige_quien_ni_cuando(asistente, admin, datos):
    quien = str(datos["medico"])
    cuerpo = {"fondo_centavos": 1, "fecha": str(hoy(asistente))}
    for extra in ({"fecha": "2020-01-01"}, {"abierta_por": quien}):
        assert asistente.post("/api/caja/apertura", json=cuerpo | extra).status_code == 422
    for extra in ({"cerrado_por": quien}, {"esperado": []}, {"consultorio_id": quien}):
        assert cerrar(asistente, CERO, **extra).status_code == 422
    assert cuantas(admin, datos, "cortes") == 0


def test_bitacora_de_caja_no_lleva_montos(asistente, admin, datos):
    abrir(asistente, 7654321)
    cerrar(asistente, CERO, nota="Nota-Privada")
    con_datos = uno(
        admin,
        "SELECT count(*) FROM bitacora WHERE consultorio_id = :c "
        "AND (datos::text LIKE '%7654321%' OR datos::text LIKE '%Privada%')",
        c=datos["consultorio"],
    )
    assert con_datos == 0
    assert {"caja.abierta", "corte.cerrado"} <= set(acciones(admin, datos))


def test_sin_sesion_no_hay_caja(app_real, datos):
    nadie = cliente_de(app_real)
    assert nadie.get("/api/caja/corte").status_code == 401
    assert abrir(nadie, 1).status_code == 401
    assert nadie.post("/api/caja/corte", json={}).status_code == 401
