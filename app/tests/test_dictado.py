"""Dictado por voz que llena la nota (IDEA.md §4 paso 3; spec 002 D1–D10, P4, P5, P7–P9, E11).

Ningún proveedor real: transcriptor y estructurador son Fakes que anotan cada llamada.
"""

import json
import logging
import uuid

import pytest

from app.routers import dictado as router_dictado
from app.routers import documentos as router_documentos
from app.services import almacenamiento, dictado, proveedores_ia
from app.services.proveedores_ia import EstructuradorFake, Proveedores, TranscriptorFake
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

WEBM = bytes.fromhex("1a45dfa3") + b"\x00" * 64
MP4 = b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 64
EJECUTABLE = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 64

TRANSCRIPCION = (
    "Paciente con dolor en hipocondrio derecho. Presión 120 sobre 80, frecuencia cardiaca 72, "
    "temperatura 36.5, peso 72 kilos, talla 168. Diagnóstico colecistitis aguda. "
    "Plan colecistectomía."
)
SALIDA = {
    "signos_vitales": {
        "ta_sistolica": 120, "ta_diastolica": 80, "fc": 72, "temperatura": 36.5,
        "peso_kg": 72, "talla_cm": 168,
    },
    "observaciones": "Dolor en hipocondrio derecho",
    "exploracion": None,
    "diagnosticos": ["Colecistitis aguda"],
    "plan": "Colecistectomía",
}  # fmt: skip


class Ia:
    """Proveedores y almacén de mentira que cada prueba conecta a la aplicación."""

    def __init__(self, transcripcion: str = TRANSCRIPCION, salida=SALIDA):
        self.transcriptor = TranscriptorFake(transcripcion)
        self.estructurador = EstructuradorFake(json.loads(json.dumps(salida)))
        self.almacen = almacenamiento.AlmacenFake()

    def proveedores(self) -> Proveedores:
        return Proveedores(self.transcriptor, self.estructurador)

    @property
    def llamadas(self) -> int:
        return len(self.transcriptor.llamadas) + len(self.estructurador.llamadas)


@pytest.fixture
def ia(app_real, admin, datos):
    """IA encendida: consultorio con IA habilitada y el paciente con `atencion` e `ia_terceros`."""
    cuenta = Ia()
    with admin.begin() as c:
        from sqlalchemy import text

        c.execute(
            text("UPDATE consultorios SET ia_habilitada = true WHERE id = :c"),
            {"c": datos["consultorio"]},
        )
    consentir(admin, datos, datos["paciente"], {"atencion": "aceptada", "ia_terceros": "aceptada"})
    app_real.dependency_overrides[router_dictado.proveedores_actuales] = cuenta.proveedores
    app_real.dependency_overrides[router_documentos.almacen_actual] = lambda: cuenta.almacen
    yield cuenta
    app_real.dependency_overrides.pop(router_dictado.proveedores_actuales, None)
    app_real.dependency_overrides.pop(router_documentos.almacen_actual, None)


def consentir(admin, datos, paciente, decisiones: dict, tipo: str = "otorgamiento") -> None:
    with admin.begin() as c:
        aviso = uno_o_nuevo_aviso(c, datos)
        insertar(
            c, "consentimientos", consultorio_id=datos["consultorio"], tipo=tipo,
            paciente_id=paciente, aviso_id=aviso, decisiones=json.dumps(decisiones),
            medio="presencial",
        )  # fmt: skip


def uno_o_nuevo_aviso(c, datos) -> uuid.UUID:
    from sqlalchemy import text

    fila = c.execute(
        text("SELECT id FROM avisos_privacidad WHERE consultorio_id = :c LIMIT 1"),
        {"c": datos["consultorio"]},
    ).first()
    if fila:
        return fila[0]
    return insertar(
        c, "avisos_privacidad", consultorio_id=datos["consultorio"], version=1,
        texto="Aviso ficticio", finalidades=json.dumps(["atencion", "ia_terceros"]),
    )  # fmt: skip


def sesion(app_real, correo):
    puerta = cliente_de(app_real)
    assert entrar(puerta, correo).status_code == 200
    return puerta


@pytest.fixture
def medico(app_real, datos):
    return sesion(app_real, datos["correo_medico"])


@pytest.fixture
def asistente(app_real, datos):
    return sesion(app_real, datos["correo_asistente"])


@pytest.fixture
def colega(admin, app_real, datos):
    """Otro médico del mismo consultorio."""
    correo = f"colega-{uuid.uuid4().hex}@ejemplo.test"
    with admin.begin() as c:
        insertar(
            c, "usuarios", consultorio_id=datos["consultorio"], nombre="Dr. Colega", rol="medico",
            correo=correo, contrasena_hash=HASH,
        )  # fmt: skip
    return sesion(app_real, correo)


def nota_nueva(cliente, datos) -> dict:
    respuesta = cliente.post("/api/consultas", json={"paciente_id": str(datos["paciente"])})
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def dictar(cliente, nota: dict, audio: bytes = WEBM, tipo: str = "audio/webm"):
    return cliente.post(
        f"/api/consultas/{nota['id']}/dictado", files={"audio": ("dictado", audio, tipo)}
    )


def resolver(cliente, solicitud_id, version: int, **secciones):
    return cliente.post(
        f"/api/dictados/{solicitud_id}/resolver", json={"version": version, **secciones}
    )


def leer_nota(cliente, nota: dict) -> dict:
    return cliente.get(f"/api/consultas/{nota['id']}").json()


def solicitudes(admin, nota: dict) -> list[dict]:
    return uno(
        admin,
        "SELECT coalesce(json_agg(row_to_json(s) ORDER BY creada_en), '[]') "
        "FROM solicitudes_ia s WHERE recurso_id = :r",
        r=nota["id"],
    )


def acciones(admin, datos) -> list[str]:
    return uno(
        admin,
        "SELECT coalesce(array_agg(accion ORDER BY creada_en, id), '{}') FROM bitacora "
        "WHERE consultorio_id = :c AND accion LIKE 'ia.%'",
        c=datos["consultorio"],
    )


def audios(admin, nota: dict) -> list[dict]:
    return uno(
        admin,
        "SELECT coalesce(json_agg(row_to_json(a)), '[]') FROM audios_dictado a "
        "WHERE consulta_id = :c",
        c=nota["id"],
    )


# --- D1, D4: la propuesta -----------------------------------------------------------------------


def test_dictado_llena_signos_vitales_del_audio(medico, datos, ia, admin):
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota)

    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["transcripcion"] == TRANSCRIPCION
    signos = cuerpo["propuesta"]["signos_vitales"]
    assert {k: signos[k] for k in ("ta_sistolica", "ta_diastolica", "fc")} == {
        "ta_sistolica": 120, "ta_diastolica": 80, "fc": 72,
    }  # fmt: skip
    # Los decimales viajan como texto, igual que en la nota (el IMC también).
    assert (signos["temperatura"], signos["peso_kg"], signos["talla_cm"]) == ("36.5", "72", "168")
    assert cuerpo["propuesta"]["diagnosticos"] == ["Colecistitis aguda"]
    assert cuerpo["propuesta"]["plan"] == "Colecistectomía"
    assert cuerpo["descartado"] == []
    # El audio se guardó (D1) y se envió una vez a cada proveedor.
    assert len(ia.almacen.claves()) == 1
    assert [a["estado"] for a in audios(admin, nota)] == ["procesado"]
    assert (len(ia.transcriptor.llamadas), len(ia.estructurador.llamadas)) == (1, 1)


def test_dictado_no_modifica_la_nota_hasta_aceptar(medico, datos, ia):
    nota = nota_nueva(medico, datos)

    assert dictar(medico, nota).status_code == 200

    despues = leer_nota(medico, nota)
    assert despues["version"] == nota["version"]
    assert despues["observaciones"] is None and despues["diagnosticos"] == []
    assert set(despues["signos_vitales"].values()) == {None}


def test_campo_no_dictado_queda_vacio(medico, datos, ia):
    # El modelo solo devuelve lo que se dijo; lo demás no se inventa ni se rellena (D4).
    ia.estructurador.salida = {"plan": "Colecistectomía"}
    nota = nota_nueva(medico, datos)

    cuerpo = dictar(medico, nota).json()

    propuesta = cuerpo["propuesta"]
    assert propuesta["plan"] == "Colecistectomía"
    assert (propuesta["observaciones"], propuesta["exploracion"]) == (None, None)
    assert propuesta["diagnosticos"] == []
    assert set(propuesta["signos_vitales"].values()) == {None}


# --- D3: la salida del modelo no es confiable ---------------------------------------------------


@pytest.mark.parametrize(
    "salida",
    [
        {**SALIDA, "signos_vitales": {**SALIDA["signos_vitales"], "imc": 25.5}},
        {**SALIDA, "firmada_en": "2026-12-27T10:00:00Z"},
        {**SALIDA, "firma": "Dr. Ficticio"},
        {**SALIDA, "total_centavos": 80000},
        {**SALIDA, "medicamentos": [{"generico": "ibuprofeno", "dosis": "400 mg"}]},
        {**SALIDA, "diagnosticos": "Colecistitis aguda"},
        {**SALIDA, "signos_vitales": {**SALIDA["signos_vitales"], "fc": "setenta"}},
        {**SALIDA, "signos_vitales": {**SALIDA["signos_vitales"], "fc": 900}},
        {**SALIDA, "plan": "x" * 4001},
        ["no", "es", "un", "objeto"],
        "texto suelto",
        None,
    ],
)
def test_salida_invalida_del_llm_se_rechaza(medico, datos, ia, admin, salida):
    ia.estructurador.salida = salida
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota)

    # Se rechaza completa: ninguna propuesta, captura manual (D3) y queda en la bitácora de IA.
    assert respuesta.status_code == 502
    assert respuesta.json()["captura_manual"] is True
    assert "propuesta" not in respuesta.json()
    (fila,) = solicitudes(admin, nota)
    assert (fila["estado_tecnico"], fila["sugerencia"]) == ("invalida", None)
    assert leer_nota(medico, nota)["version"] == nota["version"]


# --- D5, D6: filtros deterministas --------------------------------------------------------------


def test_signo_vital_que_no_esta_en_la_transcripcion_se_descarta(medico, datos, ia):
    # El modelo agrega una frecuencia respiratoria y una saturación que nadie dijo.
    ia.estructurador.salida = {
        **SALIDA,
        "signos_vitales": {**SALIDA["signos_vitales"], "fr": 18, "spo2": 97},
    }
    nota = nota_nueva(medico, datos)

    cuerpo = dictar(medico, nota).json()

    signos = cuerpo["propuesta"]["signos_vitales"]
    assert (signos["fr"], signos["spo2"], signos["fc"]) == (None, None, 72)
    assert {(d["campo"], d["motivo"]) for d in cuerpo["descartado"]} == {
        ("fr", "no encontrado en el dictado"),
        ("spo2", "no encontrado en el dictado"),
    }


def test_diagnostico_que_no_fue_dictado_se_descarta(medico, datos, ia):
    ia.estructurador.salida = {
        **SALIDA,
        "diagnosticos": ["Colecistitis aguda", "Diabetes tipo 2", "Hipertensión arterial"],
    }
    nota = nota_nueva(medico, datos)

    cuerpo = dictar(medico, nota).json()

    assert cuerpo["propuesta"]["diagnosticos"] == ["Colecistitis aguda"]
    assert {d["campo"] for d in cuerpo["descartado"]} == {"diagnosticos"}


@pytest.mark.parametrize(
    ("dictado_dicho", "propuesto", "se_conserva"),
    [
        ("Diagnóstico COLECISTITIS AGUDA.", "colecistitis aguda", True),  # sin mayúsculas
        ("diagnostico colecistitis aguda", "Colecistitis Aguda", True),  # sin acentos
        ("Cursa con diabetes tipo 2 de años", "Diabetes tipo 1", False),  # el número cuenta
        ("Diagnóstico ERC estadio 3", "ERC", True),  # las siglas se conservan
        ("Diagnóstico ERC estadio 3", "ERC estadio 4", False),
        ("Colecistitis crónica", "Colecistitis aguda", False),  # la palabra peor respaldada
    ],
)
def test_el_filtro_de_diagnosticos_es_literal_y_conserva_numeros_y_siglas(
    dictado_dicho, propuesto, se_conserva
):
    conservados, _ = dictado.filtrar_diagnosticos([propuesto], dictado_dicho)

    assert (conservados == [propuesto]) is se_conserva


# --- D2: solo el médico autor, solo un borrador -------------------------------------------------


def test_dictado_solo_en_borrador_del_autor(medico, colega, asistente, datos, ia):
    nota = nota_nueva(medico, datos)

    assert dictar(colega, nota).status_code == 403
    assert dictar(asistente, nota).status_code == 403
    assert ia.llamadas == 0
    assert dictar(medico, nota).status_code == 200

    medico.post(f"/api/consultas/{nota['id']}/firmar", json={})  # incompleta: sigue siendo borrador
    completa = medico.patch(
        f"/api/consultas/{nota['id']}",
        json={
            "version": nota["version"], "observaciones": "Dolor ficticio",
            "diagnosticos": ["Colecistitis ficticia"], "plan": "Plan ficticio",
        },
    ).json()  # fmt: skip
    assert medico.post(f"/api/consultas/{nota['id']}/firmar").status_code == 200
    llamadas = ia.llamadas
    assert completa["estado"] == "borrador"
    assert dictar(medico, nota).status_code == 409
    assert ia.llamadas == llamadas


def test_dictar_en_una_nota_inexistente_o_ajena_responde_404(medico, datos, ia, admin):
    ajeno = crear_consultorio(admin)
    with admin.begin() as c:
        consulta = insertar(
            c, "consultas", consultorio_id=ajeno["consultorio"], paciente_id=ajeno["paciente"],
            medico_id=ajeno["medico"],
        )  # fmt: skip

    assert dictar(medico, {"id": str(consulta)}).status_code == 404
    assert dictar(medico, {"id": str(uuid.uuid4())}).status_code == 404
    assert ia.llamadas == 0


# --- D7: aceptar, editar o descartar ------------------------------------------------------------


def test_aceptar_propuesta_pasa_por_las_validaciones_de_la_nota(medico, datos, ia, admin):
    nota = nota_nueva(medico, datos)
    cuerpo = dictar(medico, nota).json()

    # Editar un signo fuera de rango se rechaza como en la captura manual (N4) y no cambia nada.
    fuera = resolver(
        medico, cuerpo["solicitud_id"], nota["version"],
        signos_vitales={"accion": "editar", "valor": {"fc": 900}},
    )  # fmt: skip
    assert fuera.status_code == 422
    assert leer_nota(medico, nota)["version"] == nota["version"]

    respuesta = resolver(
        medico, cuerpo["solicitud_id"], nota["version"],
        signos_vitales={"accion": "aceptar"},
        observaciones={"accion": "editar", "valor": "Dolor ficticio editado"},
        diagnosticos={"accion": "aceptar"},
        plan={"accion": "descartar"},
    )  # fmt: skip

    assert respuesta.status_code == 200, respuesta.text
    guardada = leer_nota(medico, nota)
    assert guardada["signos_vitales"]["fc"] == 72
    assert guardada["imc"] == "25.5"  # lo calcula el servidor (N2): 72 / 1.68²
    assert guardada["observaciones"] == "Dolor ficticio editado"
    assert guardada["diagnosticos"] == ["Colecistitis aguda"]
    assert guardada["plan"] is None and guardada["exploracion"] is None
    (fila,) = solicitudes(admin, nota)
    assert fila["resultado"] == "editada"
    assert fila["resultado_por_campo"] == {
        "signos_vitales": "aceptada", "observaciones": "editada",
        "diagnosticos": "aceptada", "plan": "descartada",
    }  # fmt: skip
    assert acciones(admin, datos) == ["ia.sugerida", "ia.editada"]


def test_descartar_todo_no_cambia_la_nota(medico, datos, ia, admin):
    nota = nota_nueva(medico, datos)
    cuerpo = dictar(medico, nota).json()

    respuesta = resolver(
        medico, cuerpo["solicitud_id"], nota["version"],
        signos_vitales={"accion": "descartar"}, plan={"accion": "descartar"},
    )  # fmt: skip

    assert respuesta.status_code == 200
    assert leer_nota(medico, nota)["version"] == nota["version"]
    assert solicitudes(admin, nota)[0]["resultado"] == "descartada"


def test_una_propuesta_se_resuelve_una_sola_vez(medico, datos, ia):
    nota = nota_nueva(medico, datos)
    cuerpo = dictar(medico, nota).json()
    primera = resolver(medico, cuerpo["solicitud_id"], 1, plan={"accion": "aceptar"})
    assert primera.status_code == 200

    segunda = resolver(medico, cuerpo["solicitud_id"], 2, plan={"accion": "aceptar"})

    assert segunda.status_code == 409


def test_resolver_con_una_version_vieja_de_la_nota_responde_409(medico, datos, ia):
    nota = nota_nueva(medico, datos)
    cuerpo = dictar(medico, nota).json()
    medico.patch(f"/api/consultas/{nota['id']}", json={"version": 1, "plan": "Otro plan"})

    respuesta = resolver(medico, cuerpo["solicitud_id"], 1, plan={"accion": "aceptar"})

    assert respuesta.status_code == 409
    assert leer_nota(medico, nota)["plan"] == "Otro plan"


def test_solo_el_autor_resuelve_la_propuesta(medico, colega, asistente, datos, ia):
    nota = nota_nueva(medico, datos)
    cuerpo = dictar(medico, nota).json()

    for otro in (colega, asistente):
        assert (
            resolver(otro, cuerpo["solicitud_id"], 1, plan={"accion": "aceptar"}).status_code == 403
        )
    assert leer_nota(medico, nota)["plan"] is None


# --- D8: falla del proveedor --------------------------------------------------------------------


def test_falla_del_proveedor_guarda_el_audio_para_reintentar(medico, datos, ia, admin):
    ia.transcriptor.falla = True
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota)

    assert respuesta.status_code == 503
    cuerpo = respuesta.json()
    assert cuerpo["captura_manual"] is True and "propuesta" not in cuerpo
    assert len(ia.almacen.claves()) == 1  # el audio quedó guardado
    (audio,) = audios(admin, nota)
    assert audio["estado"] == "pendiente de reintento" and str(audio["id"]) == cuerpo["audio_id"]
    assert [s["estado_tecnico"] for s in solicitudes(admin, nota)] == ["fallo_proveedor"]
    assert leer_nota(medico, nota)["version"] == nota["version"]  # la captura manual sigue abierta

    # El proveedor vuelve: se reintenta sin volver a grabar.
    ia.transcriptor.falla = False
    reintento = medico.post(f"/api/dictados/audios/{cuerpo['audio_id']}/reintentar")

    assert reintento.status_code == 200, reintento.text
    assert reintento.json()["propuesta"]["plan"] == "Colecistectomía"
    assert len(ia.almacen.claves()) == 1
    assert [a["estado"] for a in audios(admin, nota)] == ["procesado"]


def test_falla_del_estructurador_tambien_guarda_el_audio(medico, datos, ia, admin):
    ia.estructurador.falla = True
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota)

    assert respuesta.status_code == 503
    assert [a["estado"] for a in audios(admin, nota)] == ["pendiente de reintento"]


def test_un_proveedor_que_tarda_de_mas_pasa_a_captura_manual(medico, datos, ia, admin, monkeypatch):
    monkeypatch.setattr(dictado, "TIEMPO_MAXIMO_IA", 0.2)
    ia.transcriptor.demora = 1.0
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota)

    assert respuesta.status_code == 503
    assert [a["estado"] for a in audios(admin, nota)] == ["pendiente de reintento"]


def test_sin_proveedor_configurado_cae_en_captura_manual(
    app_real, medico, datos, ia, admin, monkeypatch
):
    # Con la IA encendida pero sin proveedor elegido, todo falla y el audio se conserva.
    monkeypatch.setenv("QUIROX_IA", "1")
    app_real.dependency_overrides.pop(router_dictado.proveedores_actuales, None)
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota)

    assert respuesta.status_code == 503
    assert [a["estado"] for a in audios(admin, nota)] == ["pendiente de reintento"]


# --- D9: bitácora de IA -------------------------------------------------------------------------


def test_sugerencia_se_registra_en_bitacora(medico, datos, ia, admin):
    nota = nota_nueva(medico, datos)

    cuerpo = dictar(medico, nota).json()

    (fila,) = solicitudes(admin, nota)
    assert fila["funcion"] == "dictado_nota"
    assert fila["usuario_id"] == str(datos["medico"])
    assert (fila["recurso_tipo"], fila["recurso_id"]) == ("consulta", nota["id"])
    assert (fila["proveedor"], fila["modelo"]) == ("fake", "fake-estructurador")
    assert fila["estado_tecnico"] == "ok" and fila["resultado"] is None
    assert fila["transcripcion"] == TRANSCRIPCION
    assert fila["sugerencia"]["plan"] == "Colecistectomía"
    assert str(fila["id"]) == cuerpo["solicitud_id"]
    assert acciones(admin, datos) == ["ia.sugerida"]

    resolver(medico, cuerpo["solicitud_id"], 1, plan={"accion": "aceptar"})

    (fila,) = solicitudes(admin, nota)
    assert (fila["resultado"], fila["resuelta_por"]) == ("aceptada", str(datos["medico"]))
    assert acciones(admin, datos) == ["ia.sugerida", "ia.aceptada"]


def test_la_bitacora_de_ia_no_guarda_el_audio_ni_texto_clinico_en_sus_datos(
    medico, datos, ia, admin
):
    nota = nota_nueva(medico, datos)
    dictar(medico, nota)

    datos_bitacora = uno(
        admin,
        "SELECT coalesce(json_agg(datos), '[]') FROM bitacora WHERE consultorio_id = :c",
        c=datos["consultorio"],
    )

    assert "colecist" not in json.dumps(datos_bitacora).lower()


# --- D10: el audio permitido --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("audio", "estado"),
    [
        (EJECUTABLE, 415),
        (b"", 415),
        (b"%PDF-1.4 no es audio", 415),
        (WEBM + b"\x00" * dictado.MAXIMO_AUDIO_BYTES, 413),
    ],
)
def test_audio_no_permitido_se_rechaza_sin_llamar_al_proveedor(
    medico, datos, ia, admin, audio, estado
):
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota, audio, tipo="audio/webm")  # el tipo declarado no cuenta

    assert respuesta.status_code == estado
    assert ia.llamadas == 0
    assert ia.almacen.claves() == [] and audios(admin, nota) == []
    assert solicitudes(admin, nota) == []


def test_se_aceptan_webm_y_mp4(medico, datos, ia):
    nota = nota_nueva(medico, datos)

    assert dictar(medico, nota, WEBM).status_code == 200
    assert dictar(medico, nota, MP4, "audio/mp4").status_code == 200
    assert [t for _, t in ia.transcriptor.llamadas] == ["audio/webm", "audio/mp4"]


def test_el_cuerpo_gigante_se_corta_antes_de_leerlo(medico, datos, ia):
    nota = nota_nueva(medico, datos)
    enorme = WEBM + b"\x00" * (dictado.MAXIMO_AUDIO_BYTES + 200_000)

    respuesta = medico.post(
        f"/api/consultas/{nota['id']}/dictado", files={"audio": ("dictado", enorme, "audio/webm")}
    )

    assert respuesta.status_code == 413
    assert ia.llamadas == 0


# --- P4, P5: consentimiento y envío mínimo ------------------------------------------------------


def test_sin_consentimiento_no_se_llama_al_proveedor_de_ia(medico, datos, ia, admin):
    consentir(admin, datos, datos["paciente"], {"ia_terceros": "negada"})  # el último decide
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota)

    assert respuesta.status_code == 403 and respuesta.json()["captura_manual"] is True
    assert ia.llamadas == 0 and ia.almacen.claves() == []


def test_consentimiento_sin_ia_terceros_no_llama_al_proveedor(medico, datos, ia, admin):
    # Un paciente que solo aceptó `atencion`; sin ningún registro tampoco hay IA (P2b).
    with admin.begin() as c:
        solo_atencion = insertar(
            c, "pacientes", consultorio_id=datos["consultorio"], nombre="Solo Atención Ficticia"
        )
        sin_registros = insertar(
            c, "pacientes", consultorio_id=datos["consultorio"], nombre="Sin Registros Ficticia"
        )
    consentir(admin, datos, solo_atencion, {"atencion": "aceptada"})

    for paciente in (solo_atencion, sin_registros):
        nota = medico.post("/api/consultas", json={"paciente_id": str(paciente)}).json()
        assert dictar(medico, nota).status_code == 403
    assert ia.llamadas == 0


def test_la_ia_apagada_en_el_consultorio_no_llama_al_proveedor(medico, datos, ia, admin):
    with admin.begin() as c:
        from sqlalchemy import text

        c.execute(
            text("UPDATE consultorios SET ia_habilitada = false WHERE id = :c"),
            {"c": datos["consultorio"]},
        )
    nota = nota_nueva(medico, datos)

    assert dictar(medico, nota).status_code == 403
    assert ia.llamadas == 0


def test_la_ia_apagada_por_entorno_no_llama_a_nadie(app_real, medico, datos, ia, monkeypatch):
    monkeypatch.delenv("QUIROX_IA", raising=False)
    app_real.dependency_overrides.pop(router_dictado.proveedores_actuales, None)
    nota = nota_nueva(medico, datos)

    respuesta = dictar(medico, nota)

    assert respuesta.status_code == 403 and respuesta.json()["captura_manual"] is True
    assert ia.llamadas == 0


def test_un_otorgamiento_posterior_vuelve_a_permitir_la_ia(medico, datos, ia, admin):
    consentir(admin, datos, datos["paciente"], {"ia_terceros": "negada"}, tipo="revocacion")
    nota = nota_nueva(medico, datos)
    assert dictar(medico, nota).status_code == 403

    consentir(admin, datos, datos["paciente"], {"atencion": "aceptada", "ia_terceros": "aceptada"})

    assert dictar(medico, nota).status_code == 200


def test_reintento_de_audio_vuelve_a_comprobar_el_consentimiento(medico, datos, ia, admin):
    ia.transcriptor.falla = True
    nota = nota_nueva(medico, datos)
    audio_id = dictar(medico, nota).json()["audio_id"]
    consentir(admin, datos, datos["paciente"], {"ia_terceros": "negada"}, tipo="revocacion")
    ia.transcriptor.falla = False
    antes = ia.llamadas

    reintento = medico.post(f"/api/dictados/audios/{audio_id}/reintentar")

    assert reintento.status_code == 403
    assert ia.llamadas == antes


def test_llamada_de_ia_no_lleva_identificadores_del_paciente(medico, datos, ia):
    nota = nota_nueva(medico, datos)

    dictar(medico, nota)

    # Solo el audio y su tipo al transcriptor; solo la transcripción al estructurador (P5).
    (audio, tipo) = ia.transcriptor.llamadas[0]
    assert audio == WEBM and tipo == "audio/webm"
    assert ia.estructurador.llamadas == [TRANSCRIPCION]
    identificadores = [str(datos[k]) for k in ("paciente", "consultorio", "medico")]
    visto = json.dumps([ia.transcriptor.llamadas[0][1], ia.estructurador.llamadas])
    assert not any(i in visto for i in identificadores) and nota["id"] not in visto


# --- P8, P9, E11 --------------------------------------------------------------------------------


def test_limite_de_llamadas_de_ia_por_usuario(medico, datos, ia, admin, monkeypatch):
    monkeypatch.setattr(dictado, "LLAMADAS_POR_HORA", 3)
    nota = nota_nueva(medico, datos)
    for _ in range(3):
        assert dictar(medico, nota).status_code == 200
    llamadas = ia.llamadas

    respuesta = dictar(medico, nota)

    assert respuesta.status_code == 429 and respuesta.json()["captura_manual"] is True
    assert ia.llamadas == llamadas


def test_otro_consultorio_no_ve_la_solicitud_de_ia(app_real, medico, datos, ia, admin):
    nota = nota_nueva(medico, datos)
    cuerpo = dictar(medico, nota).json()
    ajeno = crear_consultorio(admin)
    ajeno_medico = sesion(app_real, ajeno["correo_medico"])

    respuesta = resolver(ajeno_medico, cuerpo["solicitud_id"], 1, plan={"accion": "aceptar"})
    reintento = ajeno_medico.post(f"/api/dictados/audios/{uuid.uuid4()}/reintentar")

    assert respuesta.status_code == 404 and reintento.status_code == 404
    assert solicitudes(admin, nota)[0]["resultado"] is None


def test_propuesta_anterior_queda_descartada_al_crear_otra(medico, datos, ia, admin):
    nota = nota_nueva(medico, datos)
    primera = dictar(medico, nota).json()
    segunda = dictar(medico, nota).json()

    filas = {s["id"]: s for s in solicitudes(admin, nota)}
    assert filas[primera["solicitud_id"]]["resultado"] == "descartada"
    assert filas[primera["solicitud_id"]]["cerrada_por_solicitud_id"] == segunda["solicitud_id"]
    assert filas[segunda["solicitud_id"]]["resultado"] is None
    # Una propuesta cerrada no se puede resolver (409).
    cerrada = resolver(medico, primera["solicitud_id"], 1, plan={"accion": "aceptar"})
    assert cerrada.status_code == 409


def test_descartar_la_propuesta_nueva_no_reabre_la_anterior(medico, datos, ia, admin):
    nota = nota_nueva(medico, datos)
    primera = dictar(medico, nota).json()
    segunda = dictar(medico, nota).json()

    resolver(medico, segunda["solicitud_id"], 1, plan={"accion": "descartar"})

    filas = {s["id"]: s for s in solicitudes(admin, nota)}
    assert filas[primera["solicitud_id"]]["resultado"] == "descartada"
    assert filas[segunda["solicitud_id"]]["resultado"] == "descartada"
    assert (
        resolver(medico, primera["solicitud_id"], 1, plan={"accion": "aceptar"}).status_code == 409
    )


# --- P7: nada clínico en los logs ---------------------------------------------------------------


def test_logs_no_contienen_datos_de_salud(medico, datos, ia, caplog):
    caplog.set_level(logging.DEBUG)
    ia.transcriptor.falla = True
    nota = nota_nueva(medico, datos)

    dictar(medico, nota)
    ia.transcriptor.falla = False
    dictar(medico, nota)

    texto = caplog.text.lower()
    for palabra in ("colecist", "hipocondrio", "120 sobre 80"):
        assert palabra not in texto


# --- El dictado no toca la receta ---------------------------------------------------------------


def test_la_propuesta_no_trae_medicamentos_ni_dinero():
    assert not {"medicamentos", "dosis", "receta", "imc", "firma", "total"} & set(
        dictado.PropuestaNota.model_fields
    )


def test_la_interfaz_de_proveedores_no_sabe_de_pacientes():
    # Las interfaces reciben bytes y texto, nunca un paciente ni un usuario (P5).
    import inspect

    firmas = [
        inspect.signature(proveedores_ia.Transcriptor.transcribir),
        inspect.signature(proveedores_ia.Estructurador.estructurar),
    ]
    nombres = {p for f in firmas for p in f.parameters}
    assert nombres == {"self", "audio", "tipo", "transcripcion"}


def test_dictados_en_paralelo_no_rebasan_el_limite(app_real, medico, datos, ia, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setattr(dictado, "LLAMADAS_POR_HORA", 2)
    ia.estructurador.demora = 0.6
    nota = nota_nueva(medico, datos)
    clientes = [sesion(app_real, datos["correo_medico"]) for _ in range(5)]

    with ThreadPoolExecutor(5) as pool:
        estados = list(pool.map(lambda c: dictar(c, nota).status_code, clientes))

    assert sorted(estados).count(200) <= 2 and 429 in estados
    assert len(ia.estructurador.llamadas) <= 2


def test_aceptar_una_seccion_vacia_no_borra_lo_escrito(medico, datos, ia):
    ia.estructurador.salida = {"plan": "Colecistectomía"}
    nota = nota_nueva(medico, datos)
    medico.patch(
        f"/api/consultas/{nota['id']}", json={"version": 1, "observaciones": "Escrito a mano"}
    )
    cuerpo = dictar(medico, nota).json()

    resolver(
        medico, cuerpo["solicitud_id"], 2,
        observaciones={"accion": "aceptar"}, plan={"accion": "aceptar"},
    )  # fmt: skip

    guardada = leer_nota(medico, nota)
    assert (guardada["observaciones"], guardada["plan"]) == ("Escrito a mano", "Colecistectomía")


def test_un_mp4_que_no_es_audio_se_rechaza(medico, datos, ia):
    heic = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64
    nota = nota_nueva(medico, datos)

    assert dictar(medico, nota, heic).status_code == 415
    assert ia.llamadas == 0
