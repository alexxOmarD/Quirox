"""Liga de documentos y expediente del paciente (IDEA.md §4 paso 5; spec 002 U1–U19)."""

import hashlib
import json
import uuid
from datetime import timedelta

import pytest

from app.routers import documentos as router_documentos
from app.services import almacenamiento
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    cliente_de,
    datos,
    entrar,
    insertar,
    motor_app,
    uno,
)

# ruff: noqa: F811

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
EJECUTABLE = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 32
FINALIDADES = ["atencion", "ia_terceros"]


class Cuenta:
    """Almacén y escáner de mentira que cada prueba conecta a la aplicación."""

    def __init__(self, resultado_escaneo: str = "limpio"):
        self.almacen = almacenamiento.AlmacenFake()
        self.escaner = almacenamiento.EscanerFake(resultado_escaneo)


@pytest.fixture
def cuenta(app_real):
    cuenta = Cuenta()
    app_real.dependency_overrides[router_documentos.almacen_actual] = lambda: cuenta.almacen
    app_real.dependency_overrides[router_documentos.escaner_actual] = lambda: cuenta.escaner
    yield cuenta
    app_real.dependency_overrides.pop(router_documentos.almacen_actual, None)
    app_real.dependency_overrides.pop(router_documentos.escaner_actual, None)


@pytest.fixture
def liga(admin, datos):
    """Consultorio con aviso vigente, un segundo paciente y una liga vigente del primero."""
    with admin.begin() as c:
        datos["aviso"] = insertar(
            c, "avisos_privacidad", consultorio_id=datos["consultorio"], version=3,
            texto="Aviso ficticio de privacidad", finalidades=json.dumps(FINALIDADES),
        )  # fmt: skip
        datos["paciente2"] = insertar(
            c, "pacientes", consultorio_id=datos["consultorio"], nombre="Otra Paciente Ficticia"
        )
    datos["token"] = nueva_liga(admin, datos, datos["paciente"])
    return datos


def nueva_liga(admin, datos, paciente, vigente: bool = True) -> str:
    token = uuid.uuid4().hex + uuid.uuid4().hex
    expira = "now() + interval '1 day'" if vigente else "now() - interval '1 minute'"
    with admin.begin() as c:
        from sqlalchemy import text

        c.execute(
            text(
                "INSERT INTO ligas_documentos (id, consultorio_id, paciente_id, creada_por, "
                f"token_hash, expira_en) VALUES (:i, :c, :p, :u, :h, {expira})"
            ),
            {
                "i": uuid.uuid4(), "c": datos["consultorio"], "p": paciente,
                "u": datos["asistente"], "h": hashlib.sha256(token.encode()).hexdigest(),
            },
        )  # fmt: skip
    return token


def subir(app_real, liga, contenido=PDF, nombre="poliza.pdf", tipo="poliza", **cambios):
    campos = {"tipo": tipo, "aviso_version": "3", "finalidades": json.dumps(FINALIDADES)}
    campos.update(cambios)
    return cliente_de(app_real).post(
        f"/api/ligas/{liga['token']}/documentos",
        data=campos,
        files={"archivo": (nombre, contenido, "application/pdf")},
    )


def sesion(app_real, correo):
    puerta = cliente_de(app_real)
    assert entrar(puerta, correo).status_code == 200
    return puerta


def conteo(admin, tabla, consultorio) -> int:
    return uno(admin, f"SELECT count(*) FROM {tabla} WHERE consultorio_id = :c", c=consultorio)


# --- La liga ---------------------------------------------------------------------------------


def test_la_asistente_genera_una_liga_de_un_solo_paciente_con_vencimiento(app_real, admin, liga):
    respuesta = sesion(app_real, liga["correo_asistente"]).post(
        "/api/ligas", json={"paciente_id": str(liga["paciente"])}
    )

    assert respuesta.status_code == 201, respuesta.text
    token = respuesta.json()["token"]
    assert len(token) >= 43  # 256 bits
    fila = uno(
        admin,
        "SELECT jsonb_build_object('hash', token_hash, 'paciente', paciente_id::text, "
        "'vigente', expira_en > now()) FROM ligas_documentos WHERE token_hash = :h",
        h=hashlib.sha256(token.encode()).hexdigest(),
    )
    assert fila == {
        "hash": hashlib.sha256(token.encode()).hexdigest(),
        "paciente": str(liga["paciente"]),
        "vigente": True,
    }
    assert uno(admin, "SELECT count(*) FROM ligas_documentos WHERE token_hash = :t", t=token) == 0


def test_no_se_genera_una_liga_para_un_paciente_de_otro_consultorio(app_real, liga, admin):
    from app.tests.test_auth import crear_consultorio

    ajeno = crear_consultorio(admin)

    respuesta = sesion(app_real, liga["correo_asistente"]).post(
        "/api/ligas", json={"paciente_id": str(ajeno["paciente"])}
    )

    assert respuesta.status_code == 404


def test_generar_una_liga_pide_sesion(app_real, liga):
    respuesta = cliente_de(app_real).post("/api/ligas", json={"paciente_id": str(liga["paciente"])})

    assert respuesta.status_code == 401


def test_liga_muestra_aviso_y_exige_consentimiento(app_real, liga, cuenta):
    respuesta = cliente_de(app_real).get(f"/api/ligas/{liga['token']}")

    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["aviso"] == {"version": 3, "texto": "Aviso ficticio de privacidad"}
    assert cuerpo["finalidades"] == FINALIDADES
    assert "application/pdf" in cuerpo["tipos_permitidos"]
    assert "paciente" not in json.dumps(cuerpo).lower()  # U11: nada del expediente


def test_liga_vencida_o_inexistente_responde_410(app_real, admin, liga, cuenta):
    vencida = nueva_liga(admin, liga, liga["paciente"], vigente=False)

    for token in (vencida, "no-existe"):
        assert cliente_de(app_real).get(f"/api/ligas/{token}").status_code == 410


# --- Subir por la liga -----------------------------------------------------------------------


def test_liga_vencida_rechaza_la_subida(app_real, admin, liga, cuenta):
    liga = {**liga, "token": nueva_liga(admin, liga, liga["paciente"], vigente=False)}

    respuesta = subir(app_real, liga)

    assert respuesta.status_code == 410
    assert conteo(admin, "archivos", liga["consultorio"]) == 0
    assert cuenta.almacen.claves() == []


def test_liga_de_un_paciente_no_sube_a_otro(app_real, admin, liga, cuenta):
    # Aunque el cuerpo traiga otro paciente, el documento es del paciente de la liga.
    respuesta = subir(app_real, liga, paciente_id=str(liga["paciente2"]))

    assert respuesta.status_code == 201, respuesta.text
    duenos = uno(
        admin,
        "SELECT jsonb_agg(paciente_id::text) FROM documentos WHERE consultorio_id = :c",
        c=liga["consultorio"],
    )
    assert duenos == [str(liga["paciente"])]


def test_rechaza_archivo_de_tipo_no_permitido(app_real, admin, liga, cuenta):
    # Un ejecutable con extensión y Content-Type de PDF: se decide por los bytes.
    respuesta = subir(app_real, liga, contenido=EJECUTABLE, nombre="poliza.pdf")

    assert respuesta.status_code == 415
    assert conteo(admin, "archivos", liga["consultorio"]) == 0
    assert cuenta.almacen.claves() == []


def test_tipo_se_decide_por_contenido_no_por_extension(app_real, admin, liga, cuenta):
    respuesta = subir(app_real, liga, contenido=PNG, nombre="foto.pdf")

    assert respuesta.status_code == 201, respuesta.text
    assert (
        uno(
            admin,
            "SELECT tipo_detectado FROM archivos WHERE consultorio_id = :c",
            c=liga["consultorio"],
        )
        == "image/png"
    )


def test_documento_subido_queda_por_revisar(app_real, admin, liga, cuenta):
    respuesta = subir(app_real, liga)

    assert respuesta.status_code == 201, respuesta.text
    documento = uno(
        admin,
        "SELECT jsonb_build_object('estado', estado, 'direccion', direccion, 'canal', canal, "
        "'tipo', tipo, 'liga', liga_id IS NOT NULL) FROM documentos WHERE consultorio_id = :c",
        c=liga["consultorio"],
    )
    assert documento == {
        "estado": "por revisar", "direccion": "recibido", "canal": "liga", "tipo": "poliza", "liga": True,
    }  # fmt: skip
    archivo = uno(
        admin,
        "SELECT jsonb_build_object('sha', sha256, 'tamano', tamano_bytes, 'clave', clave_almacen) "
        "FROM archivos WHERE consultorio_id = :c",
        c=liga["consultorio"],
    )
    assert archivo["sha"] == hashlib.sha256(PDF).hexdigest()
    assert archivo["tamano"] == len(PDF)
    assert cuenta.almacen.leer(archivo["clave"]) == PDF


def test_nombre_del_cliente_no_se_usa_como_ruta(app_real, admin, liga, cuenta):
    respuesta = subir(app_real, liga, nombre="../../etc/Paciente-Ficticia-poliza.pdf")

    assert respuesta.status_code == 201, respuesta.text
    clave = uno(
        admin, "SELECT clave_almacen FROM archivos WHERE consultorio_id = :c", c=liga["consultorio"]
    )
    assert clave.isalnum() and len(clave) >= 32
    assert cuenta.almacen.claves() == [clave]


def test_el_paciente_solo_recibe_recibido(app_real, liga, cuenta):
    respuesta = subir(app_real, liga)

    assert respuesta.json() == {"estado": "recibido"}  # U11


def test_subida_sin_consentimiento_se_rechaza(app_real, admin, liga, cuenta):
    casos = [
        {"aviso_version": "2"},  # no es la versión vigente
        {"finalidades": "[]"},
        {"finalidades": json.dumps(["ia_terceros"])},  # sin atencion
        {"finalidades": json.dumps(["atencion", "venta_de_datos"])},  # finalidad desconocida
        {"finalidades": "no es json"},
    ]

    for caso in casos:
        assert subir(app_real, liga, **caso).status_code == 422, caso

    assert conteo(admin, "archivos", liga["consultorio"]) == 0
    assert conteo(admin, "consentimientos", liga["consultorio"]) == 0
    assert cuenta.almacen.claves() == []


def test_paciente_puede_subir_negando_ia_terceros(app_real, admin, liga, cuenta):
    respuesta = subir(app_real, liga, finalidades=json.dumps(["atencion"]))

    assert respuesta.status_code == 201, respuesta.text
    fila = uno(
        admin,
        "SELECT jsonb_build_object('decisiones', decisiones, 'medio', medio, 'tipo', tipo, "
        "'paciente', paciente_id::text, 'aviso', aviso_id::text) FROM consentimientos "
        "WHERE consultorio_id = :c",
        c=liga["consultorio"],
    )
    assert fila == {
        "decisiones": {"atencion": "aceptada", "ia_terceros": "negada"},
        "medio": "liga",
        "tipo": "otorgamiento",
        "paciente": str(liga["paciente"]),
        "aviso": str(liga["aviso"]),
    }


def test_liga_registra_consentimiento_una_sola_vez(app_real, admin, liga, cuenta):
    assert subir(app_real, liga, finalidades=json.dumps(["atencion"])).status_code == 201

    # La segunda subida de la liga no cambia nada, envíe lo que envíe.
    segunda = subir(app_real, liga, finalidades=json.dumps(FINALIDADES), aviso_version="1")

    assert segunda.status_code == 201, segunda.text
    assert conteo(admin, "consentimientos", liga["consultorio"]) == 1
    decisiones = uno(
        admin,
        "SELECT decisiones FROM consentimientos WHERE consultorio_id = :c",
        c=liga["consultorio"],
    )
    assert decisiones["ia_terceros"] == "negada"


def test_rechaza_archivo_mayor_al_limite(app_real, admin, liga, cuenta, monkeypatch):
    monkeypatch.setattr(almacenamiento, "MAXIMO_BYTES", 64)

    grande = subir(app_real, liga, contenido=PDF + b"x" * 200)
    vacio = subir(app_real, liga, contenido=b"")

    assert grande.status_code == 413
    assert vacio.status_code == 422
    assert conteo(admin, "archivos", liga["consultorio"]) == 0
    assert cuenta.almacen.claves() == []


def test_liga_limita_el_numero_de_archivos(app_real, admin, liga, cuenta, monkeypatch):
    monkeypatch.setattr(almacenamiento, "MAXIMO_POR_LIGA", 2)

    estados = [subir(app_real, liga).status_code for _ in range(3)]

    assert estados == [201, 201, 429]
    assert conteo(admin, "archivos", liga["consultorio"]) == 2


def test_documento_recibido_avisa_al_consultorio(app_real, admin, liga, cuenta):
    assert subir(app_real, liga, nombre="Paciente-Ficticia.pdf").status_code == 201

    evento = uno(
        admin,
        "SELECT datos FROM eventos WHERE consultorio_id = :c AND tipo = 'documento.recibido'",
        c=liga["consultorio"],
    )
    assert set(evento) <= {"documento_id", "paciente_id"}
    assert "Paciente-Ficticia" not in json.dumps(evento)


# --- Ver y descargar -------------------------------------------------------------------------


def _documento(app_real, admin, liga) -> dict:
    assert subir(app_real, liga).status_code == 201
    return uno(
        admin,
        "SELECT jsonb_build_object('documento', d.id::text, 'archivo', d.archivo_id::text) "
        "FROM documentos d WHERE d.consultorio_id = :c",
        c=liga["consultorio"],
    )


def test_descarga_requiere_url_firmada_vigente(app_real, admin, liga, cuenta):
    ids = _documento(app_real, admin, liga)
    puerta = sesion(app_real, liga["correo_asistente"])

    dada = puerta.get(f"/api/documentos/{ids['documento']}/url")

    assert dada.status_code == 200, dada.text
    descarga = puerta.get(dada.json()["url"])
    assert descarga.status_code == 200
    assert descarga.content == PDF


def test_descarga_lleva_cabeceras_de_aislamiento(app_real, admin, liga, cuenta):
    ids = _documento(app_real, admin, liga)
    puerta = sesion(app_real, liga["correo_asistente"])

    descarga = puerta.get(puerta.get(f"/api/documentos/{ids['documento']}/url").json()["url"])

    assert descarga.headers["content-disposition"].startswith("attachment")
    assert descarga.headers["x-content-type-options"] == "nosniff"
    assert descarga.headers["content-security-policy"] == "sandbox"


def test_url_firmada_vencida_o_alterada_se_rechaza(app_real, admin, liga, cuenta, monkeypatch):
    ids = _documento(app_real, admin, liga)
    puerta = sesion(app_real, liga["correo_asistente"])
    url = puerta.get(f"/api/documentos/{ids['documento']}/url").json()["url"]

    alterada = url[:-4] + ("aaaa" if not url.endswith("aaaa") else "bbbb")
    de_otro = url.replace(ids["archivo"], str(uuid.uuid4()))
    monkeypatch.setattr(almacenamiento, "VIDA_URL", timedelta(seconds=-1))
    vencida = puerta.get(puerta.get(f"/api/documentos/{ids['documento']}/url").json()["url"])

    assert puerta.get(alterada).status_code == 403
    assert puerta.get(de_otro).status_code == 403
    assert vencida.status_code == 403


def test_archivo_sin_escaneo_limpio_no_se_descarga(app_real, admin, liga, cuenta):
    cuenta.escaner.resultado = "pendiente"
    ids = _documento(app_real, admin, liga)
    puerta = sesion(app_real, liga["correo_asistente"])

    respuesta = puerta.get(f"/api/documentos/{ids['documento']}/url")

    assert respuesta.status_code == 409


def test_archivo_infectado_se_rechaza_y_se_borra(app_real, admin, liga, cuenta):
    cuenta.escaner.resultado = "infectado"

    assert subir(app_real, liga).status_code == 201

    fila = uno(
        admin,
        "SELECT jsonb_build_object('estado', d.estado, 'borrado', a.borrado_en IS NOT NULL, "
        "'escaneo', a.escaneo) FROM documentos d JOIN archivos a ON a.id = d.archivo_id "
        "WHERE d.consultorio_id = :c",
        c=liga["consultorio"],
    )
    assert fila == {"estado": "rechazado", "borrado": True, "escaneo": "infectado"}
    assert cuenta.almacen.claves() == []


def test_archivo_no_tiene_url_publica(app_real, admin, liga, cuenta):
    ids = _documento(app_real, admin, liga)
    puerta = sesion(app_real, liga["correo_asistente"])
    url = puerta.get(f"/api/documentos/{ids['documento']}/url").json()["url"]

    anonimo = cliente_de(app_real).get(url)

    assert anonimo.status_code == 401


def test_otro_consultorio_no_descarga_el_documento(app_real, admin, liga, cuenta):
    from app.tests.test_auth import crear_consultorio

    ids = _documento(app_real, admin, liga)
    ajeno = crear_consultorio(admin)

    respuesta = sesion(app_real, ajeno["correo_asistente"]).get(
        f"/api/documentos/{ids['documento']}/url"
    )

    assert respuesta.status_code == 404


def test_descarga_de_documento_queda_en_bitacora(app_real, admin, liga, cuenta):
    ids = _documento(app_real, admin, liga)
    puerta = sesion(app_real, liga["correo_asistente"])
    assert (
        puerta.get(puerta.get(f"/api/documentos/{ids['documento']}/url").json()["url"]).status_code
        == 200
    )

    fila = uno(
        admin,
        "SELECT datos FROM bitacora WHERE consultorio_id = :c AND accion = 'documento.descargado'",
        c=liga["consultorio"],
    )
    assert fila["documento_id"] == ids["documento"]


def test_la_bandeja_lista_los_documentos_por_revisar(app_real, admin, liga, cuenta):
    _documento(app_real, admin, liga)

    respuesta = sesion(app_real, liga["correo_asistente"]).get(
        "/api/documentos", params={"estado": "por revisar"}
    )

    assert respuesta.status_code == 200, respuesta.text
    assert [d["estado"] for d in respuesta.json()] == ["por revisar"]
    assert respuesta.json()[0]["paciente_id"] == str(liga["paciente"])


# --- Revisar ---------------------------------------------------------------------------------


def test_asistente_confirma_documento_por_revisar(app_real, admin, liga, cuenta):
    ids = _documento(app_real, admin, liga)

    respuesta = sesion(app_real, liga["correo_asistente"]).post(
        f"/api/documentos/{ids['documento']}/confirmar", json={"tipo": "constancia_fiscal"}
    )

    assert respuesta.status_code == 200, respuesta.text
    fila = uno(
        admin,
        "SELECT jsonb_build_object('estado', estado, 'tipo', tipo, 'por', revisado_por::text) "
        "FROM documentos WHERE id = :d",
        d=ids["documento"],
    )
    assert fila == {
        "estado": "confirmado",
        "tipo": "constancia_fiscal",
        "por": str(liga["asistente"]),
    }
    assert (
        uno(
            admin,
            "SELECT count(*) FROM bitacora WHERE consultorio_id = :c AND accion = 'documento.confirmado'",
            c=liga["consultorio"],
        )
        == 1
    )


def test_rechazo_de_documento_guarda_motivo(app_real, admin, liga, cuenta):
    ids = _documento(app_real, admin, liga)
    puerta = sesion(app_real, liga["correo_asistente"])

    sin_motivo = puerta.post(f"/api/documentos/{ids['documento']}/rechazar", json={})
    con_motivo = puerta.post(
        f"/api/documentos/{ids['documento']}/rechazar", json={"motivo": "Foto borrosa, no se lee"}
    )

    assert sin_motivo.status_code == 422
    assert con_motivo.status_code == 200, con_motivo.text
    fila = uno(
        admin,
        "SELECT jsonb_build_object('estado', estado, 'motivo', motivo_rechazo) FROM documentos WHERE id = :d",
        d=ids["documento"],
    )
    assert fila == {"estado": "rechazado", "motivo": "Foto borrosa, no se lee"}
    assert (
        puerta.post(
            f"/api/documentos/{ids['documento']}/confirmar", json={"tipo": "poliza"}
        ).status_code
        == 409
    )


# --- Subir desde el consultorio --------------------------------------------------------------


def test_subida_del_consultorio_pasa_las_mismas_validaciones(app_real, admin, liga, cuenta):
    puerta = sesion(app_real, liga["correo_asistente"])
    datos_ok = {"paciente_id": str(liga["paciente"]), "tipo": "estudio"}

    malo = puerta.post(
        "/api/documentos",
        data=datos_ok,
        files={"archivo": ("a.pdf", EJECUTABLE, "application/pdf")},
    )
    bueno = puerta.post(
        "/api/documentos", data=datos_ok, files={"archivo": ("a.pdf", PDF, "application/pdf")}
    )

    assert malo.status_code == 415
    assert bueno.status_code == 201, bueno.text
    fila = uno(
        admin,
        "SELECT jsonb_build_object('canal', canal, 'direccion', direccion, 'estado', estado) "
        "FROM documentos WHERE consultorio_id = :c",
        c=liga["consultorio"],
    )
    assert fila == {"canal": "consultorio", "direccion": "recibido", "estado": "por revisar"}


def test_subida_del_consultorio_a_paciente_ajeno_es_404(app_real, admin, liga, cuenta):
    from app.tests.test_auth import crear_consultorio

    ajeno = crear_consultorio(admin)

    respuesta = sesion(app_real, liga["correo_asistente"]).post(
        "/api/documentos",
        data={"paciente_id": str(ajeno["paciente"]), "tipo": "estudio"},
        files={"archivo": ("a.pdf", PDF, "application/pdf")},
    )

    assert respuesta.status_code == 404


# --- Hallazgos de la revisión de seguridad -----------------------------------------------------


def test_el_token_de_la_liga_no_aparece_en_los_logs_de_acceso():
    import logging

    from app.main import redactar_acceso

    registro = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("1.2.3.4:5", "POST", "/api/ligas/SECRETO123/documentos", "1.1", 201), None,
    )  # fmt: skip
    firmado = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
        ("1.2.3.4:5", "GET", "/api/archivos/abc?vence=1&firma=deadbeef", "1.1", 200), None,
    )  # fmt: skip

    redactar_acceso(registro)
    redactar_acceso(firmado)

    assert "SECRETO123" not in registro.getMessage()
    assert "deadbeef" not in firmado.getMessage()


def test_un_cuerpo_enorme_se_corta_antes_de_leerlo(app_real, admin, liga, cuenta):
    puerta = cliente_de(app_real)

    respuesta = puerta.post(
        f"/api/ligas/{liga['token']}/documentos",
        content=b"x",
        headers={
            "Content-Length": str(almacenamiento.MAXIMO_BYTES * 3),
            "Content-Type": "multipart/form-data; boundary=x",
        },
    )

    assert respuesta.status_code == 413
    assert conteo(admin, "archivos", liga["consultorio"]) == 0


def test_una_firma_no_ascii_se_rechaza_con_403_no_con_500(app_real, admin, liga, cuenta):
    ids = _documento(app_real, admin, liga)
    puerta = sesion(app_real, liga["correo_asistente"])
    url = puerta.get(f"/api/documentos/{ids['documento']}/url").json()["url"]

    respuesta = puerta.get(url.split("firma=")[0] + "firma=%C3%B1")

    assert respuesta.status_code == 403


def test_liga_revocada_rechaza_la_subida(app_real, admin, liga, cuenta):
    puerta = sesion(app_real, liga["correo_asistente"])
    creada = puerta.post("/api/ligas", json={"paciente_id": str(liga["paciente"])}).json()
    nueva = {**liga, "token": creada["token"]}
    assert subir(app_real, nueva).status_code == 201

    revocada = puerta.post(f"/api/ligas/{creada['id']}/revocar")

    assert revocada.status_code == 200, revocada.text
    assert subir(app_real, nueva).status_code == 410
    assert cliente_de(app_real).get(f"/api/ligas/{creada['token']}").status_code == 410
