"""Ficha única del paciente (QRX-026, IDEA.md §1): un renglón por hecho, con quién lo capturó."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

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
from app.tests.test_documentos import PDF, cuenta, liga, subir  # noqa: F401
from app.tests.test_libro import (  # noqa: F401
    _entrar,
    asistente,
    cargo_ok,
    linea,
    medico,
    pago_ok,
    revertir_pago,
)

# ruff: noqa: F811

MEDICO, ASISTENTE = "Dra. Ficticia Uno", "Asistente Ficticia Dos"


def dia(n: int) -> datetime:
    return datetime(2026, 3, n, 15, tzinfo=UTC)


@pytest.fixture
def personas(admin, datos):
    """Cada quien con su nombre: con el mismo no se vería a quién se atribuye cada dato."""
    for rol, nombre in (("medico", MEDICO), ("asistente", ASISTENTE)):
        cambiar(admin, "UPDATE usuarios SET nombre = :n WHERE id = :u", n=nombre, u=datos[rol])
    return datos


def ficha(cliente, datos, paciente=None) -> dict:
    respuesta = cliente.get(f"/api/pacientes/{paciente or datos['paciente']}/ficha")
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def de_tipo(cuerpo, tipo) -> list[dict]:
    return [e for e in cuerpo["eventos"] if e["tipo"] == tipo]


def el(cuerpo, tipo) -> dict:
    eventos = de_tipo(cuerpo, tipo)
    assert len(eventos) == 1, (tipo, [e["tipo"] for e in cuerpo["eventos"]])
    return eventos[0]


def fila(admin, datos, tabla, /, **valores) -> uuid.UUID:
    with admin.begin() as c:
        return insertar(c, tabla, consultorio_id=datos["consultorio"], **valores)


def nota(admin, datos, **valores) -> uuid.UUID:
    base = {"paciente_id": datos["paciente"], "medico_id": datos["medico"]}
    return fila(admin, datos, "consultas", **base | valores)


def receta(admin, datos, consulta) -> uuid.UUID:
    """Receta y medicamentos en la misma transacción: la base no deja agregar después."""
    propio = {"consultorio_id": datos["consultorio"]}
    with admin.begin() as c:
        id_ = insertar(
            c, "recetas", **propio, consulta_id=consulta, paciente_id=datos["paciente"],
            medico_id=datos["medico"], folio=f"REC-{uuid.uuid4().hex[:6]}",
            copia_emisor="{}", copia_paciente="{}",
        )  # fmt: skip
        for orden, generico in enumerate(("Paracetamol", "Ketorolaco"), 1):
            insertar(
                c, "receta_medicamentos", **propio, receta_id=id_, orden=orden, generico=generico,
                presentacion="Tabletas", dosis="1", via="Oral", frecuencia="Cada 8 h",
                duracion="3 días",
            )  # fmt: skip
    return id_


def tramite(admin, datos, caso, **valores) -> uuid.UUID:
    id_ = fila(
        admin, datos, "tramites", paciente_id=datos["paciente"], caso_id=caso,
        aseguradora="Seguros Ficticios", modalidad="pago_directo", estado_desde=dia(20), **valores,
    )  # fmt: skip
    return id_


def factura(admin, datos) -> uuid.UUID:
    archivo = fila(
        admin, datos, "archivos", clave_almacen=uuid.uuid4().hex, tamano_bytes=10,
        tipo_detectado="application/xml", sha256="0" * 64, escaneo="limpio",
    )  # fmt: skip
    return fila(
        admin, datos, "facturas", paciente_id=datos["paciente"], uuid_fiscal=uuid.uuid4(),
        total_centavos=50000, forma_pago="03", rfc_receptor="XAXX010101000",
        xml_archivo_id=archivo, creada_en=dia(25),
    )  # fmt: skip


def cita_por_api(admin, cliente, datos, **cambios) -> dict:
    sede = fila(admin, datos, "sedes", nombre="Sede Ficticia")
    inicio = datetime.now(UTC) + timedelta(days=2)  # siempre por venir, sin fecha que caduque
    cuerpo = {
        "paciente_id": str(datos["paciente"]), "medico_id": str(datos["medico"]),
        "sede_id": str(sede), "inicio": inicio.isoformat(), "fin": (inicio + timedelta(minutes=30)).isoformat(),
        "tipo": "consulta",
    }  # fmt: skip
    respuesta = cliente.post("/api/citas", json=cuerpo | cambios)
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def cirugia_por_api(cliente, datos) -> str:
    cuerpo = {
        "paciente_id": str(datos["paciente"]), "medico_id": str(datos["medico"]),
        "procedimiento": "Colecistectomía ficticia", "hospital": "Hospital Ficticio",
        "fecha": "2027-03-04T15:00:00Z", "origen": "programada",
    }  # fmt: skip
    respuesta = cliente.post("/api/cirugias", json=cuerpo)
    assert respuesta.status_code == 201, respuesta.text
    casos = [e for e in ficha(cliente, datos)["eventos"] if e["tipo"] == "cirugia"]
    return casos[0]["id"] if casos else ""


def subir_en_consultorio(cliente, datos):
    respuesta = cliente.post(
        "/api/documentos",
        data={"paciente_id": str(datos["paciente"]), "tipo": "estudio"},
        files={"archivo": ("a.pdf", PDF, "application/pdf")},
    )
    assert respuesta.status_code == 201, respuesta.text


# --- Los dos criterios --------------------------------------------------------------------------


def test_ficha_reune_eventos_de_todos_los_modulos(admin, personas, medico, asistente, cuenta):
    consulta = nota(admin, personas, creada_en=dia(2), diagnosticos=["Colecistitis ficticia"])
    receta(admin, personas, consulta)
    caso = fila(
        admin, personas, "casos", paciente_id=personas["paciente"], medico_id=personas["medico"],
        procedimiento="Colecistectomía ficticia", hospital="Hospital Ficticio", fecha=dia(10),
        origen="programada",
    )  # fmt: skip
    tramite(admin, personas, caso)
    factura(admin, personas)
    subir_en_consultorio(asistente, personas)
    cargo_ok(asistente, personas, caso, linea(80000))
    pago_ok(asistente, personas, 30000)
    cita_por_api(admin, asistente, personas)

    cuerpo = ficha(medico, personas)

    tipos = {e["tipo"] for e in cuerpo["eventos"]}
    assert tipos == {
        "cita", "consulta", "receta", "cirugia", "seguro", "documento", "factura", "cargo", "pago",
    }  # fmt: skip
    fechas = [datetime.fromisoformat(e["fecha"]) for e in cuerpo["eventos"]]
    assert fechas == sorted(fechas)
    assert [e["tipo"] for e in cuerpo["eventos"]][:4] == [
        "consulta",
        "cirugia",
        "seguro",
        "factura",
    ]
    assert cuerpo["eventos"][-1]["tipo"] == "cita"  # la que viene
    assert el(cuerpo, "consulta")["detalle"] == "Colecistitis ficticia"
    assert el(cuerpo, "receta")["detalle"] == "Paracetamol, Ketorolaco"
    assert el(cuerpo, "cirugia")["titulo"] == "Colecistectomía ficticia"
    assert "Seguros Ficticios" in el(cuerpo, "seguro")["titulo"]
    assert el(cuerpo, "cargo")["monto_centavos"] == 80000
    assert el(cuerpo, "pago")["monto_centavos"] == 30000
    assert el(cuerpo, "factura")["monto_centavos"] == 50000
    assert cuerpo["paciente"]["nombre"] == "Paciente Ficticia"


def test_ficha_muestra_quien_capturo_cada_dato(admin, personas, medico, asistente, cuenta):
    consulta = nota(
        admin, personas, estado="firmada", firmada_en=dia(2), firmada_por=personas["medico"],
        huella_sha256="0" * 64,
    )  # fmt: skip
    fila(
        admin, personas, "adendas", consulta_id=consulta, autor_id=personas["medico"],
        texto="Texto ficticio",
    )  # fmt: skip
    receta(admin, personas, consulta)
    caso = cirugia_por_api(asistente, personas)
    id_tramite = tramite(admin, personas, caso)
    for de, a, por in ((None, "borrador", "asistente"), ("borrador", "enviado", "medico")):
        fila(
            admin, personas, "tramite_historial", tramite_id=id_tramite, de=de, a=a,
            por=personas[por], en=dia(20 if de is None else 21), datos="{}",
        )  # fmt: skip
    subir_en_consultorio(asistente, personas)
    cargo_ok(asistente, personas, caso, linea(80000))
    pago_ok(medico, personas, 30000)
    cita_por_api(admin, asistente, personas)

    # La cirugía la hace el médico, pero la capturó la asistente: son datos distintos.
    for lector in (medico, asistente):
        autores = {e["tipo"]: e["capturado_por"] for e in ficha(lector, personas)["eventos"]}
        assert autores == {
            "cita": ASISTENTE, "consulta": MEDICO, "adenda": MEDICO, "receta": MEDICO,
            "cirugia": ASISTENTE, "seguro": ASISTENTE, "documento": ASISTENTE,
            "cargo": ASISTENTE, "pago": MEDICO,
        }  # fmt: skip


# --- Lo que no debe pasar -----------------------------------------------------------------------


def test_lo_que_no_tiene_registro_no_se_atribuye_a_nadie(admin, personas, medico):
    sede = fila(admin, personas, "sedes", nombre="Sede Ficticia")
    fila(
        admin, personas, "citas", medico_id=personas["medico"], sede_id=sede,
        paciente_id=personas["paciente"], inicio=dia(1), fin=dia(1).replace(hour=16),
        tipo="consulta",
    )  # fmt: skip
    factura(admin, personas)

    cuerpo = ficha(medico, personas)

    for tipo in ("cita", "factura"):
        assert el(cuerpo, tipo)["capturado_por"] is None
        assert el(cuerpo, tipo)["por_el_paciente"] is False


def test_lo_que_manda_el_paciente_dice_que_fue_el_paciente(
    app_real, admin, personas, liga, medico, asistente, cuenta
):
    fila(
        admin, personas, "solicitudes", folio="SOL-000001", nombre="Paciente Ficticia",
        telefono="55 2222 1111", motivo="Dolor ficticio", tipo="cita", estado="convertida",
        paciente_id=personas["paciente"],
    )  # fmt: skip
    assert subir(app_real, liga).status_code == 201
    documento = el(ficha(medico, personas), "documento")
    assert (documento["por_el_paciente"], documento["capturado_por"]) == (True, None)

    # Revisarlo no cambia quién lo mandó: se dice aparte.
    confirmado = asistente.post(
        f"/api/documentos/{documento['id']}/confirmar", json={"tipo": "poliza"}
    )
    assert confirmado.status_code == 200, confirmado.text

    cuerpo = ficha(medico, personas)
    documento, solicitud = el(cuerpo, "documento"), el(cuerpo, "solicitud")
    assert (documento["por_el_paciente"], documento["capturado_por"]) == (True, None)
    assert documento["revisado_por"] == ASISTENTE
    assert (solicitud["por_el_paciente"], solicitud["titulo"]) == (True, "Solicitud SOL-000001")


def test_un_pago_revertido_no_parece_dos_pagos(personas, medico, asistente):
    pago = pago_ok(asistente, personas, 30000)
    assert revertir_pago(asistente, pago["id"], "Se capturó dos veces").status_code == 201

    cuerpo = ficha(medico, personas)

    original, reverso = de_tipo(cuerpo, "pago")
    assert (original["id"], original["estado"], original["monto_centavos"]) == (
        pago["id"], "revertido", 30000,
    )  # fmt: skip
    assert (reverso["estado"], reverso["monto_centavos"]) == ("reverso", -30000)
    assert "Se capturó dos veces" in reverso["detalle"]


def test_la_nota_descartada_no_aparece_y_lo_cancelado_dice_que_lo_esta(admin, personas, medico):
    nota(admin, personas, estado="descartada")
    cambiar(
        admin,
        "UPDATE recetas SET estado = 'cancelada', cancelada_en = now(), "
        "motivo_cancelacion = 'Dosis equivocada' WHERE id = :r",
        r=receta(admin, personas, nota(admin, personas)),
    )

    cuerpo = ficha(medico, personas)

    assert el(cuerpo, "consulta")["estado"] == "borrador"
    assert el(cuerpo, "receta")["estado"] == "cancelada"


def test_el_saldo_es_el_del_estado_de_cuenta(admin, personas, medico, asistente):
    caso = cirugia_por_api(asistente, personas)
    cargo_ok(
        asistente, personas, caso, linea(80000), linea(50000, responsable="aseguradora")
    )  # fmt: skip

    saldo = ficha(medico, personas)["saldo"]

    ruta = f"/api/pacientes/{personas['paciente']}/estado-cuenta"
    assert saldo["total_centavos"] == medico.get(ruta).json()["saldo_centavos"] == 130000
    assert saldo["aseguradora_centavos"] == 50000
    assert saldo["a_favor_centavos"] == 0

    pago_ok(asistente, personas, 90000)  # debía 80000: lo que sobra queda a favor
    saldo = ficha(medico, personas)["saldo"]
    assert (saldo["total_centavos"], saldo["a_favor_centavos"]) == (50000, 10000)


def test_la_ficha_trae_alergias_y_poliza(admin, personas, medico):
    cambiar(
        admin, "UPDATE pacientes SET alergias = :a WHERE id = :p",
        a=["Penicilina"], p=personas["paciente"],
    )  # fmt: skip
    fila(
        admin, personas, "polizas", paciente_id=personas["paciente"],
        aseguradora="Seguros Ficticios", numero="F-1",
    )  # fmt: skip

    paciente = ficha(medico, personas)["paciente"]

    assert paciente["alergias"] == ["Penicilina"]
    assert paciente["aseguradoras"] == ["Seguros Ficticios"]


def test_no_mezcla_pacientes_ni_consultorios(app_real, admin, personas, medico):
    otra = fila(admin, personas, "pacientes", nombre="Otra Ficticia")
    nota(admin, personas, paciente_id=otra)
    assert ficha(medico, personas)["eventos"] == []
    assert len(ficha(medico, personas, otra)["eventos"]) == 1

    ajeno = _entrar(app_real, crear_consultorio(admin), "medico")
    ruta = f"/api/pacientes/{personas['paciente']}/ficha"
    assert ajeno.get(ruta).status_code == 404
    assert medico.get(f"/api/pacientes/{uuid.uuid4()}/ficha").status_code == 404
    assert cliente_de(app_real).get(ruta).status_code == 401
