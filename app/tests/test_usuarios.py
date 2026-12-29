"""Invitaciones y administración de usuarios (QRX-032, spec 001 I1–I8, R6 y S4).

Contra PostgreSQL con una cuenta que solo es miembro de `quirox_app`, como `test_aislamiento`.
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    CLAVE,
    HASH,
    ORIGEN,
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

NOMBRE = "Persona Invitada"
CLAVE_NUEVA = "otra-contrasena-ficticia-9"


@pytest.fixture
def otro(admin):
    return crear_consultorio(admin)


def como(app_real, correo: str):
    puerta = cliente_de(app_real)
    assert entrar(puerta, correo).status_code == 200
    return puerta


def correo_nuevo() -> str:
    return f"Invitada-{uuid.uuid4().hex}@Ejemplo.Test"


def invitar(puerta, correo: str, rol: str = "asistente"):
    return puerta.post("/api/invitaciones", json={"correo": correo, "rol": rol})


def token_de(respuesta) -> str:
    return respuesta.json()["liga"].rsplit("/", 1)[1]


def aceptar(app_real, token: str, contrasena: str = CLAVE_NUEVA, nombre: str = NOMBRE):
    return cliente_de(app_real).post(
        "/api/invitaciones/aceptar",
        json={"token": token, "nombre": nombre, "contrasena": contrasena},
    )


def segundo_medico(admin, datos) -> dict:
    with admin.begin() as c:
        correo = f"medico2-{uuid.uuid4().hex}@ejemplo.test"
        usuario = insertar(
            c, "usuarios", consultorio_id=datos["consultorio"], correo=correo,
            nombre="Medico Dos Ficticio", contrasena_hash=HASH, rol="medico",
        )  # fmt: skip
    return {"id": usuario, "correo": correo}


def test_medico_invita_usuario(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])
    correo = correo_nuevo()

    respuesta = invitar(medico, correo, "asistente")

    assert respuesta.status_code == 201
    liga = respuesta.json()["liga"]
    assert liga.startswith(f"{ORIGEN}/#/invitacion/")
    token = token_de(respuesta)
    fila = uno(
        admin,
        "SELECT row_to_json(i) FROM invitaciones i WHERE correo = :c",
        c=correo.lower(),
    )
    assert fila["consultorio_id"] == str(datos["consultorio"])
    assert fila["creada_por"] == str(datos["medico"])
    assert fila["rol"] == "asistente"
    assert fila["token_hash"] != token  # en la base solo queda el hash
    assert token not in str(fila)
    vence = datetime.fromisoformat(fila["expira_en"])
    assert timedelta(hours=71) < vence - datetime.now(UTC) < timedelta(hours=73)


def test_asistente_no_puede_invitar(app_real, admin, datos):
    asistente = como(app_real, datos["correo_asistente"])

    respuesta = invitar(asistente, correo_nuevo())

    assert respuesta.status_code == 403
    assert uno(admin, "SELECT count(*) FROM invitaciones WHERE consultorio_id = :c",
               c=datos["consultorio"]) == 0  # fmt: skip


def test_aceptar_invitacion_crea_usuario_en_el_consultorio(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])
    correo = correo_nuevo()
    token = token_de(invitar(medico, correo, "medico"))

    respuesta = aceptar(app_real, token)

    assert respuesta.status_code == 201
    usuario = uno(
        admin, "SELECT row_to_json(u) FROM usuarios u WHERE correo = :c", c=correo.lower()
    )
    assert usuario["consultorio_id"] == str(datos["consultorio"])
    assert usuario["rol"] == "medico"
    assert usuario["nombre"] == NOMBRE
    assert usuario["activo"] is True
    assert usuario["contrasena_hash"].startswith("$argon2id$")
    assert CLAVE_NUEVA not in str(usuario)
    assert entrar(cliente_de(app_real), correo, CLAVE_NUEVA).status_code == 200


def test_aceptar_con_contrasena_corta_responde_422(app_real, admin, datos):
    token = token_de(invitar(como(app_real, datos["correo_medico"]), correo_nuevo()))

    assert aceptar(app_real, token, "corta").status_code == 422

    # La liga sigue sirviendo: la contraseña rechazada no la consumió.
    assert aceptar(app_real, token).status_code == 201


def test_invitacion_vencida_o_usada_se_rechaza(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])
    vencida = token_de(invitar(medico, correo_nuevo()))
    revocada = token_de(invitar(medico, correo_nuevo()))
    usada = token_de(invitar(medico, correo_nuevo()))
    cambiar(admin, "UPDATE invitaciones SET expira_en = now() - interval '1 minute' "
            "WHERE token_hash = encode(sha256(convert_to(:t, 'UTF8')), 'hex')", t=vencida)  # fmt: skip
    cambiar(admin, "UPDATE invitaciones SET revocada_en = now() "
            "WHERE token_hash = encode(sha256(convert_to(:t, 'UTF8')), 'hex')", t=revocada)  # fmt: skip
    assert aceptar(app_real, usada).status_code == 201

    respuestas = [aceptar(app_real, t) for t in (vencida, revocada, usada, "token-que-no-existe")]

    assert {r.status_code for r in respuestas} == {410}
    # Misma respuesta para todas: no se distingue por qué falló (I4).
    assert len({r.text for r in respuestas}) == 1


def test_invitacion_no_mueve_usuarios_entre_consultorios(app_real, admin, datos, otro):
    ajeno = como(app_real, otro["correo_medico"])
    token = token_de(invitar(ajeno, datos["correo_asistente"], "medico"))

    respuesta = aceptar(app_real, token)

    assert respuesta.status_code == 410
    fila = uno(
        admin,
        "SELECT json_build_object('n', count(*), 'c', min(consultorio_id::text), 'r', min(rol)) "
        "FROM usuarios WHERE correo = :c",
        c=datos["correo_asistente"],
    )
    assert fila == {"n": 1, "c": str(datos["consultorio"]), "r": "asistente"}


def test_invitar_no_revela_correos_de_otro_consultorio(app_real, datos, otro):
    medico = como(app_real, datos["correo_medico"])

    existe_en_otro = invitar(medico, otro["correo_medico"])
    no_existe = invitar(medico, correo_nuevo())

    assert existe_en_otro.status_code == no_existe.status_code == 201
    assert existe_en_otro.json().keys() == no_existe.json().keys()


def test_desactivar_usuario_cierra_sus_sesiones(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])
    asistente = como(app_real, datos["correo_asistente"])
    assert asistente.get("/api/auth/yo").status_code == 200

    respuesta = medico.post(f"/api/usuarios/{datos['asistente']}/desactivar")

    assert respuesta.status_code == 204
    assert asistente.get("/api/auth/yo").status_code == 401
    assert uno(admin, "SELECT count(*) FROM sesiones WHERE usuario_id = :u AND revocada_en IS NULL",
               u=datos["asistente"]) == 0  # fmt: skip


def test_usuario_desactivado_no_entra_y_conserva_registros(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])
    como(app_real, datos["correo_asistente"])  # deja una sesión para comprobar que se conserva
    antes = uno(admin, "SELECT count(*) FROM sesiones WHERE usuario_id = :u", u=datos["asistente"])

    assert medico.post(f"/api/usuarios/{datos['asistente']}/desactivar").status_code == 204

    assert entrar(cliente_de(app_real), datos["correo_asistente"]).status_code == 401
    fila = uno(admin, "SELECT row_to_json(u) FROM usuarios u WHERE id = :u", u=datos["asistente"])
    assert fila["activo"] is False
    assert fila["consultorio_id"] == str(datos["consultorio"])
    assert uno(admin, "SELECT count(*) FROM sesiones WHERE usuario_id = :u",
               u=datos["asistente"]) == antes  # fmt: skip


def test_desactivar_revoca_sus_invitaciones(app_real, admin, datos):
    segundo = segundo_medico(admin, datos)
    otro_medico = como(app_real, segundo["correo"])
    token = token_de(invitar(otro_medico, correo_nuevo()))
    primero = como(app_real, datos["correo_medico"])

    assert primero.post(f"/api/usuarios/{segundo['id']}/desactivar").status_code == 204

    assert uno(admin, "SELECT revocada_en IS NOT NULL FROM invitaciones WHERE creada_por = :u",
               u=segundo["id"]) is True  # fmt: skip
    assert aceptar(app_real, token).status_code == 410


def test_invitacion_solo_se_usa_una_vez(app_real, admin, datos):
    token = token_de(invitar(como(app_real, datos["correo_medico"]), correo_nuevo()))

    with ThreadPoolExecutor(2) as pool:
        resultados = list(pool.map(lambda _: aceptar(app_real, token).status_code, range(2)))

    assert sorted(resultados) == [201, 410]
    assert uno(admin, "SELECT count(*) FROM usuarios WHERE consultorio_id = :c AND rol = 'asistente'",
               c=datos["consultorio"]) == 2  # fmt: skip


def test_invitacion_de_quien_ya_no_esta_activo_se_rechaza(app_real, admin, datos):
    segundo = segundo_medico(admin, datos)
    token = token_de(invitar(como(app_real, segundo["correo"]), correo_nuevo()))
    cambiar(admin, "UPDATE usuarios SET activo = false WHERE id = :u", u=segundo["id"])

    assert aceptar(app_real, token).status_code == 410


def test_no_se_puede_quitar_el_ultimo_medico(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])

    assert medico.post(f"/api/usuarios/{datos['medico']}/desactivar").status_code == 409
    assert (
        medico.post(f"/api/usuarios/{datos['medico']}/rol", json={"rol": "asistente"}).status_code
        == 409
    )

    # Dos médicos que se desactivan entre sí a la vez: no pueden quedar los dos fuera.
    segundo = segundo_medico(admin, datos)
    otro_medico = como(app_real, segundo["correo"])
    with ThreadPoolExecutor(2) as pool:
        codigos = list(pool.map(
            lambda par: par[0].post(f"/api/usuarios/{par[1]}/desactivar").status_code,
            [(medico, segundo["id"]), (otro_medico, datos["medico"])],
        ))  # fmt: skip
    # El que llega segundo ya no administra (403) o ve que desactivaría al último médico (409).
    assert codigos != [204, 204]
    assert uno(admin, "SELECT count(*) FROM usuarios WHERE consultorio_id = :c AND rol = 'medico' "
               "AND activo", c=datos["consultorio"]) >= 1  # fmt: skip


def test_cambiar_rol_de_otro_usuario(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])

    assert (
        medico.post(f"/api/usuarios/{datos['asistente']}/rol", json={"rol": "medico"}).status_code
        == 204
    )

    assert uno(admin, "SELECT rol FROM usuarios WHERE id = :u", u=datos["asistente"]) == "medico"


def test_medico_degradado_pierde_sus_invitaciones_pendientes(app_real, admin, datos):
    segundo = segundo_medico(admin, datos)
    token = token_de(invitar(como(app_real, segundo["correo"]), correo_nuevo(), "medico"))
    primero = como(app_real, datos["correo_medico"])

    assert (
        primero.post(f"/api/usuarios/{segundo['id']}/rol", json={"rol": "asistente"}).status_code
        == 204
    )

    assert aceptar(app_real, token).status_code == 410


def test_liga_de_quien_ya_no_es_medico_no_sirve_aunque_siga_viva(app_real, admin, datos):
    # Carrera: el creador baja a asistente justo después de crear la liga, sin que se revoque.
    segundo = segundo_medico(admin, datos)
    token = token_de(invitar(como(app_real, segundo["correo"]), correo_nuevo(), "medico"))
    cambiar(admin, "UPDATE usuarios SET rol = 'asistente' WHERE id = :u", u=segundo["id"])

    assert aceptar(app_real, token).status_code == 410


def test_liga_de_un_correo_ya_registrado_no_se_puede_repetir(app_real, admin, datos, otro):
    ajeno = como(app_real, otro["correo_medico"])
    token = token_de(invitar(ajeno, datos["correo_asistente"]))

    assert aceptar(app_real, token).status_code == 410

    assert uno(admin, "SELECT revocada_en IS NOT NULL FROM invitaciones WHERE creada_por = :u",
               u=otro["medico"]) is True  # fmt: skip


def aparato_de(admin, datos, persona: str) -> str:
    """Los avisos de esa persona en su aparato, ligados a su sesión abierta."""
    endpoint = f"https://fcm.googleapis.com/fcm/send/{uuid.uuid4().hex}"
    sesion = uno(admin, "SELECT id FROM sesiones WHERE usuario_id = :u", u=datos[persona])
    with admin.begin() as c:
        insertar(
            c, "suscripciones_push", consultorio_id=datos["consultorio"],
            usuario_id=datos[persona], sesion_id=sesion, endpoint=endpoint, p256dh="p", auth="a",
        )  # fmt: skip
    return endpoint


def test_desactivar_no_se_traba_con_un_alta_de_avisos(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])
    como(app_real, datos["correo_asistente"])
    aparato = aparato_de(admin, datos, "asistente")
    segundo = segundo_medico(admin, datos)
    como(app_real, segundo["correo"])
    sesion = uno(admin, "SELECT id FROM sesiones WHERE usuario_id = :u", u=segundo["id"])

    with admin.connect() as alta, ThreadPoolExecutor(1) as pool:
        # El segundo médico entra en el aparato de ella: su alta ya tomó la fila de los avisos.
        alta.execute(
            text("SELECT id FROM suscripciones_push WHERE endpoint = :e FOR UPDATE"), {"e": aparato}
        )
        baja = pool.submit(medico.post, f"/api/usuarios/{datos['asistente']}/desactivar")
        with pytest.raises(TimeoutError):
            baja.result(timeout=1)  # espera esa fila para borrarla
        # Ligarla a su nombre pide un candado sobre su usuario: la baja no debe tenerlo cerrado.
        alta.execute(
            text(
                "UPDATE suscripciones_push SET usuario_id = :u, sesion_id = :s WHERE endpoint = :e"
            ),
            {"u": segundo["id"], "s": sesion, "e": aparato},
        )
        alta.commit()
        assert baja.result(timeout=10).status_code == 204

    assert uno(admin, "SELECT activo FROM usuarios WHERE id = :u", u=datos["asistente"]) is False
    abiertas = "SELECT count(*) FROM sesiones WHERE usuario_id = :u AND revocada_en IS NULL"
    assert uno(admin, abiertas, u=datos["asistente"]) == 0
    dueno = "SELECT usuario_id FROM suscripciones_push WHERE endpoint = :e"
    assert uno(admin, dueno, e=aparato) == segundo["id"]


def test_cambiar_rol_no_se_traba_con_un_alta_de_avisos(app_real, admin, datos):
    medico = como(app_real, datos["correo_medico"])
    como(app_real, datos["correo_asistente"])
    aparato = aparato_de(admin, datos, "asistente")
    segundo = segundo_medico(admin, datos)
    como(app_real, segundo["correo"])
    sesion = uno(admin, "SELECT id FROM sesiones WHERE usuario_id = :u", u=segundo["id"])

    with admin.connect() as alta, ThreadPoolExecutor(1) as pool:
        alta.execute(
            text(
                "UPDATE suscripciones_push SET usuario_id = :u, sesion_id = :s WHERE endpoint = :e"
            ),
            {"u": segundo["id"], "s": sesion, "e": aparato},
        )
        cambio = pool.submit(
            medico.post, f"/api/usuarios/{datos['asistente']}/rol", json={"rol": "medico"}
        )
        try:
            codigo = cambio.result(timeout=5).status_code
        except TimeoutError:
            codigo = "esperó al alta"
        alta.commit()

    assert codigo == 204
