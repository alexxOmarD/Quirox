"""Verificación en dos pasos (spec 001, T1-T5). El reloj siempre se inyecta, nunca se espera."""

import base64
from datetime import UTC, datetime

import pytest

from app.config import settings
from app.services import auth, dos_pasos
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    CLAVE,
    COOKIE,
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

# RFC 6238, Apéndice B (SHA-1, secreto ASCII de 20 bytes): tiempo -> código de 8 dígitos.
SECRETO_RFC = b"12345678901234567890"
VECTORES_RFC = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]


@pytest.mark.parametrize(("segundos", "esperado"), VECTORES_RFC)
def test_totp_coincide_con_los_vectores_del_rfc_6238(segundos, esperado):
    assert dos_pasos.codigo_totp(SECRETO_RFC, segundos // 30, digitos=8) == esperado


def test_totp_de_seis_digitos_es_el_final_del_de_ocho():
    assert dos_pasos.codigo_totp(SECRETO_RFC, 59 // 30) == "287082"


def test_paso_valido_acepta_la_ventana_y_rechaza_fuera_de_ella():
    paso = 1000
    for desfase, aceptado in [(-2, False), (-1, True), (0, True), (1, True), (2, False)]:
        codigo = dos_pasos.codigo_totp(SECRETO_RFC, paso + desfase)
        esperado = paso + desfase if aceptado else None
        assert dos_pasos.paso_valido(SECRETO_RFC, codigo, paso) == esperado


def test_paso_valido_rechaza_codigos_mal_formados():
    for codigo in ["", "12345", "abcdef", "1234567"]:
        assert dos_pasos.paso_valido(SECRETO_RFC, codigo, 1000) is None


LLAVE = bytes(range(32))


def test_el_secreto_cifrado_vuelve_igual_y_no_se_ve_en_claro():
    secreto = dos_pasos.nuevo_secreto()
    guardado = dos_pasos.cifrar(secreto, LLAVE)
    assert secreto not in guardado
    assert dos_pasos.descifrar(guardado, LLAVE) == secreto


def test_cifrar_no_repite_el_resultado_y_una_llave_distinta_no_abre():
    secreto = dos_pasos.nuevo_secreto()
    assert dos_pasos.cifrar(secreto, LLAVE) != dos_pasos.cifrar(secreto, LLAVE)
    with pytest.raises(dos_pasos.LlaveIncorrecta):
        dos_pasos.descifrar(dos_pasos.cifrar(secreto, LLAVE), bytes(32))


def test_sin_llave_valida_cifrar_falla_cerrado():
    for llave in (b"", b"corta", None):
        with pytest.raises(dos_pasos.LlaveIncorrecta):
            dos_pasos.cifrar(b"x" * 20, llave)


def test_codigos_de_respaldo_son_distintos_y_solo_se_guarda_su_hash():
    claros, hashes = dos_pasos.codigos_respaldo()
    assert len(set(claros)) == len(claros) == len(hashes) == 10
    assert not set(claros) & set(hashes)
    assert dos_pasos.hash_codigo(claros[0].upper().replace("-", " ")) == hashes[0]


def test_uri_otpauth_lleva_secreto_emisor_y_cuenta_escapados():
    uri = dos_pasos.uri_otpauth(b"12345678901234567890", "dra@clinica.mx", "Quirox")
    assert uri.startswith("otpauth://totp/Quirox:dra%40clinica.mx?")
    assert "secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ" in uri
    assert "issuer=Quirox" in uri


def test_matriz_qr_es_cuadrada_de_booleanos():
    matriz = dos_pasos.matriz_qr("otpauth://totp/Quirox:a%40b.mx?secret=GEZDGNBV")
    assert len(matriz) >= 21
    assert all(len(fila) == len(matriz) for fila in matriz)
    assert any(any(fila) for fila in matriz)


# --- Login con segundo paso (spec 001, T1-T5), contra PostgreSQL ---------------------------------

AHORA = 1_800_000_000.0  # un instante fijo: ninguna prueba espera el reloj de verdad
PASO = dos_pasos.paso_en(AHORA)


@pytest.fixture
def reloj(monkeypatch):
    monkeypatch.setattr(dos_pasos, "reloj", lambda: AHORA)


@pytest.fixture
def llave(monkeypatch):
    monkeypatch.setattr(settings, "llave_dos_pasos", base64.b64encode(LLAVE).decode())


def activar_2fa(admin, datos, usuario="medico", respaldo=()):
    """Deja al usuario con el segundo paso ya activo; devuelve su secreto."""
    secreto = dos_pasos.nuevo_secreto()
    with admin.begin() as c:
        insertar(
            c, "segundos_factores", consultorio_id=datos["consultorio"], usuario_id=datos[usuario],
            secreto_cifrado=dos_pasos.cifrar(
                secreto, LLAVE, f"{datos['consultorio']}:{datos[usuario]}"
            ), activo_en=datetime.now(UTC),
        )  # fmt: skip
        for codigo in respaldo:
            insertar(
                c, "codigos_respaldo", consultorio_id=datos["consultorio"],
                usuario_id=datos[usuario], codigo_hash=dos_pasos.hash_codigo(codigo, LLAVE),
            )  # fmt: skip
    return secreto


def primer_paso(cliente, datos):
    respuesta = entrar(cliente, datos["correo_medico"])
    assert respuesta.status_code == 200
    return respuesta


def segundo_paso(cliente, boleto, codigo):
    return cliente.post("/api/auth/login", json={"boleto": boleto, "codigo": codigo})


def sesiones(admin, datos) -> int:
    return uno(admin, "SELECT count(*) FROM sesiones WHERE usuario_id = :u", u=datos["medico"])


def test_codigo_totp_valido_completa_el_login(admin, app_real, datos, reloj, llave):
    secreto = activar_2fa(admin, datos)
    cliente = cliente_de(app_real)

    paso1 = primer_paso(cliente, datos)
    assert paso1.json()["usuario"] is None and paso1.json()["boleto"]
    assert COOKIE not in cliente.cookies and sesiones(admin, datos) == 0

    codigo = dos_pasos.codigo_totp(secreto, PASO)
    paso2 = segundo_paso(cliente, paso1.json()["boleto"], codigo)
    assert paso2.status_code == 200
    assert paso2.json()["usuario"]["id"] == str(datos["medico"])
    assert COOKIE in cliente.cookies and sesiones(admin, datos) == 1
    assert cliente.get("/api/auth/yo").json()["id"] == str(datos["medico"])


def test_codigo_invalido_no_completa_el_login(admin, app_real, datos, reloj, llave):
    secreto = activar_2fa(admin, datos)
    cliente = cliente_de(app_real)
    boleto = primer_paso(cliente, datos).json()["boleto"]

    malo = dos_pasos.codigo_totp(secreto, PASO + 10)
    respuesta = segundo_paso(cliente, boleto, malo)
    assert respuesta.status_code == 401
    assert COOKIE not in cliente.cookies and sesiones(admin, datos) == 0
    assert "set-cookie" not in respuesta.headers


def test_codigo_de_respaldo_solo_sirve_una_vez(admin, app_real, datos, reloj, llave):
    activar_2fa(admin, datos, respaldo=["abcde-23456"])
    cliente = cliente_de(app_real)
    primero = segundo_paso(cliente, primer_paso(cliente, datos).json()["boleto"], "ABCDE-23456")
    assert primero.status_code == 200

    otro = cliente_de(app_real)
    segundo = segundo_paso(otro, primer_paso(otro, datos).json()["boleto"], "abcde-23456")
    assert segundo.status_code == 401
    assert sesiones(admin, datos) == 1


def test_codigo_totp_no_se_reutiliza(admin, app_real, datos, reloj, llave):
    secreto = activar_2fa(admin, datos)
    codigo = dos_pasos.codigo_totp(secreto, PASO)
    cliente = cliente_de(app_real)
    assert (
        segundo_paso(cliente, primer_paso(cliente, datos).json()["boleto"], codigo).status_code
        == 200
    )

    otro = cliente_de(app_real)
    repetido = segundo_paso(otro, primer_paso(otro, datos).json()["boleto"], codigo)
    assert repetido.status_code == 401
    assert sesiones(admin, datos) == 1


def test_boleto_2fa_vence_y_limita_intentos(admin, app_real, datos, reloj, llave, monkeypatch):
    secreto = activar_2fa(admin, datos)
    bueno = dos_pasos.codigo_totp(secreto, PASO)
    malo = dos_pasos.codigo_totp(secreto, PASO + 10)

    cliente = cliente_de(app_real)
    boleto = primer_paso(cliente, datos).json()["boleto"]
    for _ in range(5):
        assert segundo_paso(cliente, boleto, malo).status_code == 401
    # Agotados los intentos, ni el código correcto sirve: hay que pedir la contraseña otra vez.
    assert segundo_paso(cliente, boleto, bueno).status_code == 401
    assert sesiones(admin, datos) == 0

    # Los fallos del segundo paso cuentan como fallos de login: esa IP queda bloqueada un rato.
    assert entrar(cliente, datos["correo_medico"]).status_code == 429

    cliente = cliente_de(app_real)
    vencido = primer_paso(cliente, datos).json()["boleto"]
    cambiar(
        admin, "UPDATE boletos_2fa SET expira_en = now() - interval '1 second' WHERE token_hash = :h",
        h=auth.hash_token(vencido),
    )  # fmt: skip
    assert segundo_paso(cliente, vencido, bueno).status_code == 401
    assert sesiones(admin, datos) == 0
    assert (
        uno(admin, "SELECT count(*) FROM boletos_2fa WHERE usuario_id = :u", u=datos["medico"]) == 1
    )


def test_el_boleto_solo_guarda_el_hash_y_no_vale_si_se_desactiva_la_cuenta(
    admin, app_real, datos, reloj, llave
):
    secreto = activar_2fa(admin, datos)
    cliente = cliente_de(app_real)
    boleto = primer_paso(cliente, datos).json()["boleto"]
    guardado = uno(
        admin, "SELECT token_hash FROM boletos_2fa WHERE usuario_id = :u", u=datos["medico"]
    )
    assert guardado == auth.hash_token(boleto) != boleto
    cambiar(admin, "UPDATE usuarios SET activo = false WHERE id = :u", u=datos["medico"])
    codigo = dos_pasos.codigo_totp(secreto, PASO)
    assert segundo_paso(cliente, boleto, codigo).status_code == 401
    assert sesiones(admin, datos) == 0


def test_medico_sin_2fa_solo_puede_activarlo(admin, app_real, datos, reloj, llave, monkeypatch):
    monkeypatch.setattr(settings, "exigir_dos_pasos", True)
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos["correo_medico"]).status_code == 200

    # Mientras no active el segundo paso, todo lo demás se le cierra.
    cambio = {"actual": "x" * 12, "nueva": "y" * 12}
    cerrado = cliente.post("/api/auth/contrasena", json=cambio)
    assert cerrado.status_code == 403 and "dos pasos" in cerrado.json()["detail"]
    assert cliente.get("/api/auth/yo").status_code == 200

    inicio = cliente.post("/api/2fa/iniciar")
    assert inicio.status_code == 200
    cuerpo = inicio.json()
    assert cuerpo["uri"].startswith("otpauth://totp/") and len(cuerpo["matriz"]) >= 21
    secreto = base64.b32decode(cuerpo["clave"])
    malo = cliente.post(
        "/api/2fa/activar",
        json={"contrasena": CLAVE, "codigo": dos_pasos.codigo_totp(secreto, PASO + 9)},
    )
    assert malo.status_code == 401
    ok = cliente.post(
        "/api/2fa/activar",
        json={"contrasena": CLAVE, "codigo": dos_pasos.codigo_totp(secreto, PASO)},
    )
    assert ok.status_code == 200 and len(ok.json()["respaldo"]) == 10

    # Ya activo: la petición llega a su endpoint (que rechaza la contraseña actual, no el segundo paso).
    abierto = cliente.post("/api/auth/contrasena", json=cambio)
    assert "dos pasos" not in abierto.json()["detail"]
    hashes = uno(
        admin, "SELECT count(*) FROM codigos_respaldo WHERE usuario_id = :u", u=datos["medico"]
    )
    assert hashes == 10


def test_el_asistente_no_necesita_segundo_paso(admin, app_real, datos, reloj, llave, monkeypatch):
    monkeypatch.setattr(settings, "exigir_dos_pasos", True)
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos["correo_asistente"]).status_code == 200
    assert cliente.get("/api/auth/yo").status_code == 200


def test_el_secreto_cifrado_no_abre_en_otra_fila():
    guardado = dos_pasos.cifrar(b"s" * 20, LLAVE, "consultorio-a:usuario-a")
    assert dos_pasos.descifrar(guardado, LLAVE, "consultorio-a:usuario-a") == b"s" * 20
    with pytest.raises(dos_pasos.LlaveIncorrecta):
        dos_pasos.descifrar(guardado, LLAVE, "consultorio-a:usuario-b")


def test_el_hash_del_codigo_de_respaldo_depende_de_la_llave():
    assert dos_pasos.hash_codigo("abcde-23456", LLAVE) != dos_pasos.hash_codigo(
        "abcde-23456", bytes(32)
    )
    assert dos_pasos.hash_codigo("abcde-23456", LLAVE) == dos_pasos.hash_codigo(
        "ABCDE 23456", LLAVE
    )


def test_activar_pide_la_contrasena_y_cierra_las_otras_sesiones(
    admin, app_real, datos, reloj, llave
):
    ladron = cliente_de(app_real)
    assert entrar(ladron, datos["correo_medico"]).status_code == 200
    medico = cliente_de(app_real)
    assert entrar(medico, datos["correo_medico"]).status_code == 200
    secreto = base64.b32decode(medico.post("/api/2fa/iniciar").json()["clave"])
    codigo = dos_pasos.codigo_totp(secreto, PASO)

    sin = medico.post(
        "/api/2fa/activar", json={"contrasena": "otra-contrasena-1", "codigo": codigo}
    )
    assert sin.status_code == 403
    assert (
        uno(admin, "SELECT count(*) FROM codigos_respaldo WHERE usuario_id = :u", u=datos["medico"])
        == 0
    )

    ok = medico.post("/api/2fa/activar", json={"contrasena": CLAVE, "codigo": codigo})
    assert ok.status_code == 200
    # La sesión que activó sigue; la otra (una cookie robada, por ejemplo) ya no.
    assert medico.get("/api/auth/yo").status_code == 200
    assert ladron.get("/api/auth/yo").status_code == 401


def test_los_fallos_del_segundo_paso_suman_aunque_cambie_la_ip(
    admin, app_real, datos, reloj, llave
):
    secreto = activar_2fa(admin, datos)
    bueno = dos_pasos.codigo_totp(secreto, PASO)
    malo = dos_pasos.codigo_totp(secreto, PASO + 10)

    primera = cliente_de(app_real)
    boleto = primer_paso(primera, datos).json()["boleto"]
    for _ in range(3):
        assert segundo_paso(primera, boleto, malo).status_code == 401

    segunda = cliente_de(app_real)
    boleto = primer_paso(segunda, datos).json()["boleto"]
    for _ in range(2):
        assert segundo_paso(segunda, boleto, malo).status_code == 401
    # Cinco fallos en total desde dos IP: ni el código correcto pasa por ahora.
    assert segundo_paso(segunda, boleto, bueno).status_code == 429
    assert sesiones(admin, datos) == 0


def test_yo_dice_si_falta_el_segundo_paso(admin, app_real, datos, reloj, llave, monkeypatch):
    monkeypatch.setattr(settings, "exigir_dos_pasos", True)
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    assert cliente.get("/api/auth/yo").json().get("falta_segundo_paso") is True
    secreto = base64.b32decode(cliente.post("/api/2fa/iniciar").json()["clave"])
    # Empezar no basta: falta hasta que se activa.
    assert cliente.get("/api/auth/yo").json()["falta_segundo_paso"] is True
    codigo = dos_pasos.codigo_totp(secreto, PASO)
    activado = cliente.post("/api/2fa/activar", json={"contrasena": CLAVE, "codigo": codigo})
    assert activado.status_code == 200
    assert cliente.get("/api/auth/yo").json()["falta_segundo_paso"] is False


def test_yo_no_pide_segundo_paso_a_la_asistente(app_real, datos, monkeypatch):
    monkeypatch.setattr(settings, "exigir_dos_pasos", True)
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos["correo_asistente"]).status_code == 200
    assert cliente.get("/api/auth/yo").json().get("falta_segundo_paso") is False


def test_yo_no_pide_segundo_paso_si_no_es_obligatorio(app_real, datos, monkeypatch):
    monkeypatch.setattr(settings, "exigir_dos_pasos", False)
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    assert cliente.get("/api/auth/yo").json().get("falta_segundo_paso") is False
