"""Avisos al teléfono (QRX-027). El proveedor es un Fake: nada sale a la red."""

import base64
import json
import os
import struct
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import text

from app.config import settings
from app.services import push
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
from app.tests.test_cirugias import registrar

# ruff: noqa: F811


def b64(dato: bytes) -> str:
    return base64.urlsafe_b64encode(dato).rstrip(b"=").decode()


def de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def punto(llave) -> bytes:
    formato = serialization.PublicFormat.UncompressedPoint
    return llave.public_key().public_bytes(serialization.Encoding.X962, formato)


def derivar(sal: bytes, material: bytes, info: bytes, largo: int) -> bytes:
    return HKDF(hashes.SHA256(), largo, sal, info).derive(material)


class Navegador:
    """Lo que hace el navegador de verdad: pide sus llaves y descifra lo que llega (RFC 8291)."""

    def __init__(self, host: str = "fcm.googleapis.com") -> None:
        self.llave = ec.generate_private_key(ec.SECP256R1())
        self.secreto = os.urandom(16)
        self.endpoint = f"https://{host}/fcm/send/{uuid.uuid4().hex}"

    @property
    def cuerpo(self) -> dict:
        return {
            "endpoint": self.endpoint,
            "p256dh": b64(punto(self.llave)),
            "auth": b64(self.secreto),
        }

    def leer(self, cuerpo: bytes) -> bytes:
        sal, (tamano, largo) = cuerpo[:16], struct.unpack("!IB", cuerpo[16:21])
        assert (tamano, largo) == (4096, 65)
        ajena = cuerpo[21:86]
        comun = self.llave.exchange(
            ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ajena)
        )
        info = b"WebPush: info\0" + punto(self.llave) + ajena
        ikm = derivar(self.secreto, comun, info, 32)
        cek = derivar(sal, ikm, b"Content-Encoding: aes128gcm\0", 16)
        nonce = derivar(sal, ikm, b"Content-Encoding: nonce\0", 12)
        claro = AESGCM(cek).decrypt(nonce, cuerpo[86:], None)
        assert claro.endswith(b"\x02")
        return claro[:-1]


class Proveedor:
    """Fake del servicio de push: anota lo que llega y responde lo que se le pida."""

    def __init__(self) -> None:
        self.enviados: list[tuple[str, bytes, dict]] = []
        self.codigo = 201

    def __call__(self, endpoint: str, cuerpo: bytes, cabeceras: dict[str, str]) -> int:
        self.enviados.append((endpoint, cuerpo, cabeceras))
        return self.codigo

    def a(self, navegador: Navegador) -> list[dict]:
        push.esperar_envios()
        propios = [c for e, c, _ in self.enviados if e == navegador.endpoint]
        return [json.loads(navegador.leer(c)) for c in propios]


@pytest.fixture
def proveedor(monkeypatch):
    privada = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
    monkeypatch.setattr(settings, "vapid_llave_privada", b64(privada.to_bytes(32, "big")))
    fake = Proveedor()
    monkeypatch.setattr(push, "transporte", fake)
    yield fake
    push.esperar_envios()


def con_sesion(app_real, correo: str):
    cliente = cliente_de(app_real)
    assert entrar(cliente, correo).status_code == 200
    return cliente


@pytest.fixture
def medico(app_real, datos):
    return con_sesion(app_real, datos["correo_medico"])


@pytest.fixture
def asistente(app_real, datos):
    return con_sesion(app_real, datos["correo_asistente"])


def suscribir(cliente, navegador: Navegador | None = None) -> Navegador:
    navegador = navegador or Navegador()
    respuesta = cliente.post("/api/push/suscripcion", json=navegador.cuerpo)
    assert respuesta.status_code == 204, respuesta.text
    return navegador


def duenos(admin, navegador: Navegador) -> int:
    sql = "SELECT count(*) FROM suscripciones_push WHERE endpoint = :e"
    return uno(admin, sql, e=navegador.endpoint)


def pendiente_para(motor_app, datos, persona) -> None:
    """Como lo hará cualquier función que asigne un pendiente: por la sesión de la aplicación."""
    from app.db import SesionApp, fijar_consultorio
    from app.models.agenda import Pendiente
    from app.services.tiempo_real import publicar

    with SesionApp(motor_app) as db:
        fijar_consultorio(db, datos["consultorio"])
        p = Pendiente(
            id=uuid.uuid4(), consultorio_id=datos["consultorio"], asignado_a=persona,
            texto="Llamar a Paciente Ficticia", origen="manual",
        )  # fmt: skip
        db.add(p)
        db.flush()
        publicar(db, "pendiente.creado", {"pendiente_id": str(p.id)})
        db.commit()


def test_suscripcion_push_se_guarda_por_usuario(admin, datos, proveedor, asistente, medico):
    navegador = suscribir(asistente)
    sql = "SELECT usuario_id FROM suscripciones_push WHERE endpoint = :e"
    assert uno(admin, sql, e=navegador.endpoint) == datos["asistente"]
    # El mismo aparato con otra persona: avisa solo a quien entró al último.
    suscribir(medico, navegador)
    assert uno(admin, sql, e=navegador.endpoint) == datos["medico"]


def test_aviso_se_envia_al_usuario_correcto(admin, datos, proveedor, asistente, medico, app_real):
    otro = crear_consultorio(admin)
    ajeno = suscribir(con_sesion(app_real, otro["correo_asistente"]))
    de_ella, de_el = suscribir(asistente), suscribir(medico)
    assert registrar(medico, datos, aseguradora="AXA").status_code == 201
    # Un solo aviso aunque la cirugía cree tres pendientes; ninguno para quien la registró.
    assert [m["url"] for m in proveedor.a(de_ella)] == ["/#/pendientes"]
    assert proveedor.a(de_el) == [] and proveedor.a(ajeno) == []


def test_sin_push_el_aviso_queda_en_la_app(datos, monkeypatch, medico, asistente):
    monkeypatch.setattr(settings, "vapid_llave_privada", None)
    enviados = Proveedor()
    monkeypatch.setattr(push, "transporte", enviados)
    assert asistente.get("/api/push").json() == {"llave_publica": None}
    cuerpo = Navegador().cuerpo
    assert asistente.post("/api/push/suscripcion", json=cuerpo).status_code == 503
    assert registrar(medico, datos).status_code == 201
    push.esperar_envios()
    assert enviados.enviados == []
    assert len(asistente.get("/api/pendientes").json()) == 2


def test_el_aviso_no_lleva_datos_del_paciente(datos, proveedor, medico, asistente):
    navegador = suscribir(asistente)
    registrar(medico, datos, aseguradora="AXA")
    (mensaje,) = proveedor.a(navegador)
    assert mensaje == {
        "titulo": "Cirugía nueva",
        "cuerpo": "Hay pendientes por preparar. Ábrelos en Quirox.",
        "url": "/#/pendientes",
    }


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/x",
        "https://127.0.0.1/x",
        "https://localhost/x",
        "https://169.254.169.254/latest/meta-data",
        "https://fcm.googleapis.com:8443/x",
        "https://fcm.googleapis.com@interno.test/x",
        "https://usuario@fcm.googleapis.com/x",
        "https://fcm.googleapis.com.malo.test/x",
        "https://malopush.apple.com/x",
        "https://push.apple.com.malo.test/x",
        "https://fcm.googleapis.com\\@interno.test/x",
        "https://fcm.googleapis.com/x\r\nHost: interno.test",
        "file:///etc/passwd",
        "https://[::1]/x",
        "https://[mal/x",
        "https://fcm.googleapis.com:puerto/x",
    ],
)
def test_direccion_desconocida_se_rechaza(admin, proveedor, asistente, endpoint):
    cuerpo = Navegador().cuerpo | {"endpoint": endpoint}
    assert asistente.post("/api/push/suscripcion", json=cuerpo).status_code == 422
    assert uno(admin, "SELECT count(*) FROM suscripciones_push WHERE endpoint=:e", e=endpoint) == 0


@pytest.mark.parametrize(
    "host",
    [
        "fcm.googleapis.com",
        "web.push.apple.com",
        "updates.push.services.mozilla.com",
        "db5p.notify.windows.com",
    ],
)
def test_proveedores_conocidos_se_aceptan(admin, proveedor, asistente, host):
    assert duenos(admin, suscribir(asistente, Navegador(host))) == 1


@pytest.mark.parametrize("codigo", [404, 410])
def test_suscripcion_vencida_se_borra(admin, datos, proveedor, medico, asistente, codigo):
    navegador = suscribir(asistente)
    proveedor.codigo = codigo
    registrar(medico, datos)
    push.esperar_envios()
    assert duenos(admin, navegador) == 0


@pytest.mark.parametrize("campo", ["p256dh", "auth"])
def test_llaves_que_no_sirven_se_rechazan(proveedor, asistente, campo):
    for malo in ("no es base64 !", b64(b"\x04" + b"\0" * 64), "AA"):
        cuerpo = Navegador().cuerpo | {campo: malo}
        assert asistente.post("/api/push/suscripcion", json=cuerpo).status_code == 422


def test_una_falla_del_proveedor_no_borra_la_suscripcion(
    admin, datos, proveedor, medico, asistente
):
    navegador = suscribir(asistente)
    proveedor.codigo = 500
    assert registrar(medico, datos).status_code == 201
    push.esperar_envios()
    assert duenos(admin, navegador) == 1


def test_un_proveedor_lento_o_caido_no_detiene_el_guardado(
    datos, proveedor, monkeypatch, medico, asistente
):
    suscribir(asistente)
    soltar, llamado = threading.Event(), threading.Event()

    def lento(*_):
        llamado.set()
        soltar.wait(10)
        raise OSError("sin red")

    monkeypatch.setattr(push, "transporte", lento)
    try:
        inicio = time.monotonic()
        assert registrar(medico, datos).status_code == 201
        assert time.monotonic() - inicio < 5
        assert llamado.wait(5)
    finally:
        soltar.set()
        push.esperar_envios()
    assert len(asistente.get("/api/pendientes").json()) == 2


def test_lo_que_no_se_guardo_no_avisa(datos, proveedor, motor_app, asistente):
    from app.db import SesionApp, fijar_consultorio
    from app.services.tiempo_real import publicar

    navegador = suscribir(asistente)
    with SesionApp(motor_app) as db:
        fijar_consultorio(db, datos["consultorio"])
        with db.begin_nested():
            publicar(db, "cirugia.registrada", {"caso_id": str(uuid.uuid4())})
        db.rollback()
        db.commit()
    assert proveedor.a(navegador) == []


def test_el_medico_recibe_el_pendiente_que_le_asignan(datos, proveedor, motor_app, medico):
    navegador = suscribir(medico)
    pendiente_para(motor_app, datos, datos["medico"])
    assert proveedor.a(navegador) == [
        {
            "titulo": "Tienes un pendiente nuevo",
            "cuerpo": "Ábrelo en Quirox.",
            "url": "/#/pendientes",
        }
    ]


def test_salir_borra_la_suscripcion(admin, proveedor, asistente):
    navegador = suscribir(asistente)
    assert asistente.post("/api/auth/logout").status_code == 204
    assert duenos(admin, navegador) == 0


def test_desactivar_al_usuario_borra_sus_suscripciones(admin, datos, proveedor, medico, asistente):
    navegador = suscribir(asistente)
    respuesta = medico.post(f"/api/usuarios/{datos['asistente']}/desactivar")
    assert respuesta.status_code in (200, 204), respuesta.text
    assert duenos(admin, navegador) == 0


def test_sesion_vencida_por_tiempo_sigue_recibiendo(admin, datos, proveedor, medico, asistente):
    """El teléfono pasa la noche guardado: el aviso es para eso. Solo salir lo apaga."""
    navegador = suscribir(asistente)
    cambiar(
        admin, "UPDATE sesiones SET usada_en = now() - interval '3 days' WHERE usuario_id = :u",
        u=datos["asistente"],
    )  # fmt: skip
    registrar(medico, datos)
    assert len(proveedor.a(navegador)) == 1


def test_dar_de_baja_borra_solo_la_propia(admin, proveedor, medico, asistente):
    navegador = suscribir(asistente)
    baja = {"endpoint": navegador.endpoint}
    assert medico.post("/api/push/baja", json=baja).status_code == 204
    assert duenos(admin, navegador) == 1
    assert asistente.post("/api/push/baja", json=baja).status_code == 204
    assert duenos(admin, navegador) == 0


def test_aparato_de_otro_consultorio_pide_suscripcion_nueva(admin, app_real, proveedor, asistente):
    navegador = suscribir(asistente)
    otro = con_sesion(app_real, crear_consultorio(admin)["correo_asistente"])
    assert otro.post("/api/push/suscripcion", json=navegador.cuerpo).status_code == 409


def test_cada_persona_guarda_diez_aparatos_como_maximo(admin, datos, proveedor, asistente):
    primero = suscribir(asistente)
    for _ in range(10):
        ultimo = suscribir(asistente)
    sql = "SELECT count(*) FROM suscripciones_push WHERE usuario_id = :u"
    assert uno(admin, sql, u=datos["asistente"]) == 10
    assert (duenos(admin, primero), duenos(admin, ultimo)) == (0, 1)


def test_cifrado_coincide_con_el_ejemplo_del_rfc_8291():
    """RFC 8291, apéndice A."""
    propia = ec.derive_private_key(
        int.from_bytes(de_b64("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"),
        ec.SECP256R1(),
    )
    cuerpo = push.cifrar(
        b"When I grow up, I want to be a watermelon",
        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
        "BTBZMqHH6r4Tts7J_aSIgg",
        sal=de_b64("DGv6ra1nlYgDCS1FRnbzlw"),
        propia=propia,
    )
    assert b64(cuerpo) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAm"
        "S6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_"
        "Qulcy4a-fN"
    )


def test_firma_vapid_la_verifica_la_llave_publica(datos, proveedor, medico, asistente):
    navegador = suscribir(asistente, Navegador("web.push.apple.com"))
    registrar(medico, datos)
    push.esperar_envios()
    ((endpoint, _, cabeceras),) = proveedor.enviados
    assert endpoint == navegador.endpoint
    assert int(cabeceras["TTL"]) > 0 and cabeceras["Content-Encoding"] == "aes128gcm"
    firma, llave = cabeceras["Authorization"].removeprefix("vapid t=").split(", k=")
    assert llave == push.llave_publica() == asistente.get("/api/push").json()["llave_publica"]
    cabeza, datos_jwt, sello = firma.split(".")
    assert json.loads(de_b64(cabeza)) == {"typ": "JWT", "alg": "ES256"}
    dicho = json.loads(de_b64(datos_jwt))
    assert (dicho["aud"], dicho["sub"]) == ("https://web.push.apple.com", ORIGEN)
    assert 0 < dicho["exp"] - time.time() < 24 * 3600
    crudo = de_b64(sello)
    der = encode_dss_signature(int.from_bytes(crudo[:32], "big"), int.from_bytes(crudo[32:], "big"))
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), de_b64(llave)).verify(
        der, f"{cabeza}.{datos_jwt}".encode(), ec.ECDSA(hashes.SHA256())
    )


@pytest.mark.parametrize(
    "mala", ["", "corta", "no es base64 !", b64(b"\0" * 32), b64(b"\xff" * 32)]
)
def test_llave_vapid_mal_escrita_apaga_los_avisos_sin_tirar_la_app(monkeypatch, caplog, mala):
    monkeypatch.setattr(settings, "vapid_llave_privada", mala)
    assert push.llave_publica() is None
    assert not mala or mala not in caplog.text


def test_la_peticion_real_llega_completa_y_no_sigue_redirecciones():
    """Sin Fake, contra un servidor local: una redirección llevaría la petición a otro destino."""
    llegaron = []

    class Local(BaseHTTPRequestHandler):
        def do_POST(self):
            cuerpo = self.rfile.read(int(self.headers["Content-Length"]))
            llegaron.append((self.path, cuerpo, self.headers["TTL"], self.headers["Authorization"]))
            self.send_response(302 if self.path == "/redirige" else 201)
            self.send_header("Location", "/interno")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = do_POST

        def log_message(self, *_):
            pass

    servidor = HTTPServer(("127.0.0.1", 0), Local)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{servidor.server_port}"
        cabeceras = {"TTL": "60", "Authorization": "vapid t=a, k=b"}
        assert push.transporte(base + "/aviso", b"\x00cifrado", cabeceras) == 201
        assert push.transporte(base + "/redirige", b"x", cabeceras) == 302
    finally:
        servidor.shutdown()
        servidor.server_close()
    assert llegaron == [
        ("/aviso", b"\x00cifrado", "60", "vapid t=a, k=b"),
        ("/redirige", b"x", "60", "vapid t=a, k=b"),
    ]


def test_un_error_inesperado_no_deshace_lo_guardado_y_queda_en_el_log(
    datos, proveedor, monkeypatch, medico, asistente, caplog
):
    def roto(*_):
        raise KeyError("https://fcm.googleapis.com/secreta")

    suscribir(asistente)
    monkeypatch.setattr(push, "_destinos", roto)
    assert registrar(medico, datos).status_code == 201
    push.esperar_envios()
    time.sleep(0.05)
    assert "no se pudieron preparar los avisos: KeyError" in caplog.text
    assert "secreta" not in caplog.text


def test_si_el_servidor_se_apaga_lo_guardado_queda(
    datos, proveedor, monkeypatch, medico, asistente
):
    class Apagado:
        def submit(self, *_):
            raise RuntimeError("cannot schedule new futures after shutdown")

    monkeypatch.setattr(push, "_hilos", Apagado())
    assert registrar(medico, datos).status_code == 201
    assert len(asistente.get("/api/pendientes").json()) == 2


def test_al_terminar_la_vida_de_la_sesion_ya_no_llegan_avisos(
    admin, datos, proveedor, medico, asistente
):
    """Para entonces el navegador ya tiró la cookie: salir no podría apagarlos."""
    navegador = suscribir(asistente)
    cambiar(
        admin, "UPDATE sesiones SET expira_en = now() - interval '1 minute' WHERE usuario_id = :u",
        u=datos["asistente"],
    )  # fmt: skip
    registrar(medico, datos)
    assert proveedor.a(navegador) == []


def test_volver_a_abrir_en_un_aparato_lo_mantiene_entre_los_diez(admin, proveedor, asistente):
    en_uso = suscribir(asistente)
    for _ in range(9):
        suscribir(asistente)
    suscribir(asistente, en_uso)
    suscribir(asistente)
    assert duenos(admin, en_uso) == 1


def test_con_demasiados_envios_en_espera_lo_guardado_queda(
    datos, proveedor, monkeypatch, medico, asistente
):
    navegador = suscribir(asistente)
    monkeypatch.setattr(push, "EN_ESPERA", 0)
    assert registrar(medico, datos).status_code == 201
    assert proveedor.a(navegador) == []


def test_suscripcion_de_sesion_terminada_se_borra(admin, datos, app_real, proveedor, asistente):
    terminada, inactiva = (
        suscribir(asistente),
        suscribir(con_sesion(app_real, datos["correo_medico"])),
    )
    cambiar(
        admin, "UPDATE sesiones SET expira_en = now() - interval '1 minute' WHERE usuario_id = :u",
        u=datos["asistente"],
    )  # fmt: skip
    cambiar(
        admin, "UPDATE sesiones SET usada_en = now() - interval '3 days' WHERE usuario_id = :u",
        u=datos["medico"],
    )  # fmt: skip
    suscribir(con_sesion(app_real, datos["correo_asistente"]))
    assert duenos(admin, terminada) == 0
    assert duenos(admin, inactiva) == 1  # el teléfono guardado sigue recibiendo


def test_un_consultorio_lleno_no_quita_avisos_a_otro(
    datos, proveedor, monkeypatch, medico, asistente
):
    from concurrent.futures import Future

    navegador = suscribir(asistente)
    monkeypatch.setattr(push, "EN_ESPERA", 2)
    lleno, espera = uuid.uuid4(), [Future(), Future()]
    monkeypatch.setattr(push, "_en_curso", {f: lleno for f in espera})
    assert registrar(medico, datos).status_code == 201
    for f in espera:
        f.set_result(0)
    assert len(proveedor.a(navegador)) == 1


def terminar_sesiones(admin, datos) -> None:
    sql = "UPDATE sesiones SET expira_en = now() - interval '1 minute' WHERE consultorio_id = :c"
    cambiar(admin, sql, c=datos["consultorio"])


def en_otro_hilo(cliente, navegador: Navegador) -> tuple[threading.Thread, list[int]]:
    codigos: list[int] = []

    def alta():
        codigos.append(cliente.post("/api/push/suscripcion", json=navegador.cuerpo).status_code)

    hilo = threading.Thread(target=alta, daemon=True)
    hilo.start()
    return hilo, codigos


def test_dos_altas_a_la_vez_no_se_traban(admin, datos, app_real, proveedor, medico, asistente):
    de_ella, de_el = suscribir(asistente), suscribir(medico)
    terminar_sesiones(admin, datos)
    ella = con_sesion(app_real, datos["correo_asistente"])
    # Él va a la mitad de su alta: ya tiene tomada su fila y aún no confirma.
    with admin.connect() as el:
        el.execute(
            text("UPDATE suscripciones_push SET creada_en = now() WHERE endpoint = :e"),
            {"e": de_el.endpoint},
        )
        hilo, codigos = en_otro_hilo(ella, de_ella)
        hilo.join(timeout=5)
        espero = hilo.is_alive()
        el.rollback()
    hilo.join(timeout=5)
    # Si ella esperara la fila de él, y él la de ella, la base cancelaría a uno de los dos.
    assert not espero
    assert codigos == [204]
    suscribir(con_sesion(app_real, datos["correo_medico"]), de_el)
    assert duenos(admin, de_ella) == duenos(admin, de_el) == 1


def test_alta_queda_activa_aunque_otra_borre_su_fila_vieja(
    admin, datos, app_real, proveedor, medico
):
    navegador = suscribir(medico)
    terminar_sesiones(admin, datos)
    el = con_sesion(app_real, datos["correo_medico"])
    with admin.connect() as ella:
        ella.execute(
            text("DELETE FROM suscripciones_push WHERE endpoint = :e"), {"e": navegador.endpoint}
        )
        hilo, codigos = en_otro_hilo(el, navegador)
        hilo.join(timeout=1)
        assert hilo.is_alive(), "el alta no llegó a cruzarse con el borrado"
        ella.commit()
    hilo.join(timeout=5)
    assert codigos == [204]
    assert duenos(admin, navegador) == 1
