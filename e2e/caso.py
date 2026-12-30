"""Harness del caso de referencia (QRX-025, IDEA.md §3-§4).

Levanta su propio servidor en `UAK_PORT` (API y web en el mismo puerto, como en producción), crea
un consultorio ficticio nuevo en la base de pruebas y recorre los pasos con dos navegadores:
celular (paciente y médico) y computadora (asistente). Las contraseñas se generan en cada corrida
y solo viven en memoria y en el entorno del proceso; nunca se escriben en el repo.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from argon2 import PasswordHasher
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.engine import Engine

RAIZ = Path(__file__).resolve().parents[1]
# Los roles son de todo el clúster: un nombre por corrida evita que dos corridas simultáneas se borren el rol.
ROL_APP = f"quirox_caso_app_{uuid.uuid4().hex[:8]}"


class NavegadorNoDisponible(RuntimeError):
    """Falta el navegador: la prueba falla con esta razón."""


def puerto() -> int:
    return int(os.environ.get("UAK_PORT", "8350"))


def insertar(conexion, tabla: str, **valores) -> uuid.UUID:
    valores.setdefault("id", uuid.uuid4())
    columnas, marcas = ", ".join(valores), ", ".join(f":{c}" for c in valores)
    conexion.execute(text(f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas})"), valores)
    return valores["id"]


def rol_de_la_app(admin: Engine) -> tuple[str, str]:
    """Cuenta de la aplicación: solo miembro de `quirox_app`, como en producción (ADR 0003)."""
    clave = secrets.token_hex(16)
    with admin.begin() as c:
        c.execute(text(f"DROP ROLE IF EXISTS {ROL_APP}"))
        c.execute(text(f"CREATE ROLE {ROL_APP} LOGIN PASSWORD '{clave}' IN ROLE quirox_app"))
    url = make_url(str(admin.url)).set(username=ROL_APP, password=clave)
    return url.render_as_string(hide_password=False), clave


def limpiar_limites_de_prueba(admin: Engine) -> None:
    """Los envíos públicos y los logins cuentan por IP, y toda corrida llega desde 127.0.0.1 (el
    navegador no puede cambiarla): sin esto, la segunda corrida de 15 min queda bloqueada. Solo se
    borran los contadores de esa IP en la base de pruebas; no hay datos de personas."""
    with admin.begin() as c:
        c.execute(text("DELETE FROM intentos_login WHERE ip = '127.0.0.1'"))


def soltar_rol(admin: Engine) -> None:
    with admin.begin() as c:
        c.execute(text(f"DROP ROLE IF EXISTS {ROL_APP}"))


def consultorio_nuevo(admin: Engine) -> dict:
    """Consultorio ficticio con médico, asistente, sede, aviso vigente y folio en SOL-000122."""
    clave = secrets.token_urlsafe(18)  # solo en memoria: no se escribe en ningún archivo
    hash_ = PasswordHasher().hash(clave)
    slug = f"caso-{uuid.uuid4().hex[:10]}"
    with admin.begin() as c:
        cid = insertar(
            c,
            "consultorios",
            nombre="Consultorio ficticio",
            slug=slug,
            domicilio="Calle ficticia 1, colonia de prueba",
        )
        c.execute(text("SELECT set_config('app.consultorio_id', :c, true)"), {"c": str(cid)})
        medico = insertar(
            c, "usuarios", consultorio_id=cid, correo=f"medico-{slug}@ejemplo.test",
            nombre="Dr. Ficticio", contrasena_hash=hash_, rol="medico", cedula="0000000",
            institucion_titulo="Universidad ficticia",
        )  # fmt: skip
        asistente = insertar(
            c, "usuarios", consultorio_id=cid, correo=f"asistente-{slug}@ejemplo.test",
            nombre="Asistente Ficticia", contrasena_hash=hash_, rol="asistente",
        )  # fmt: skip
        sede = insertar(c, "sedes", consultorio_id=cid, nombre="Consultorio centro")
        insertar(
            c, "avisos_privacidad", consultorio_id=cid, version=1,
            texto="Aviso ficticio de prueba; no tiene validez legal.",
            finalidades=json.dumps(["atencion", "ia_terceros"]),
        )  # fmt: skip
        insertar(c, "contadores", consultorio_id=cid, nombre="solicitud", valor=122)
    return {"consultorio": cid, "slug": slug, "medico": medico, "asistente": asistente,
            "sede": sede, "clave": clave, "correo_medico": f"medico-{slug}@ejemplo.test",
            "correo_asistente": f"asistente-{slug}@ejemplo.test"}  # fmt: skip


def esperar_servidor(base: str, proceso: subprocess.Popen, limite_s: float = 60) -> None:
    fin = time.monotonic() + limite_s
    while time.monotonic() < fin:
        if proceso.poll() is not None:
            raise RuntimeError(f"el servidor terminó con código {proceso.returncode}")
        try:
            with urllib.request.urlopen(f"{base}/api/health", timeout=2) as r:
                if r.status == 200:
                    return
        except OSError:
            time.sleep(0.3)
    raise RuntimeError("el servidor no respondió a /api/health")


def arrancar_servidor(url_app: str) -> subprocess.Popen:
    entorno = {
        **os.environ,
        "APP_DATABASE_URL": url_app,
        "ORIGEN_APP": f"http://localhost:{puerto()}",
    }
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--no-proxy-headers",
         "--host", "127.0.0.1", "--port", str(puerto())],
        cwd=RAIZ, env=entorno, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip


def detener_servidor(proceso: subprocess.Popen) -> None:
    proceso.terminate()
    try:
        proceso.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proceso.kill()
        proceso.wait()


PDF_FICTICIO = b"%PDF-1.4\n% documento ficticio de prueba (QRX-025)\n%%EOF\n"


def _pedir(contexto, base: str, metodo: str, ruta: str, cuerpo=None, cabeceras=None, **kw):
    """Llamada real a la API con la sesión del contexto del navegador (cookies compartidas)."""
    cab = {"Origin": base, **(cabeceras or {})}
    if cuerpo is not None and "multipart" not in kw:
        kw["data"] = cuerpo
    respuesta = contexto.request.fetch(base + ruta, method=metodo, headers=cab, **kw)
    if not respuesta.ok:
        raise AssertionError(
            f"{metodo} {ruta} respondió {respuesta.status}: {respuesta.text()[:300]}"
        )
    texto = respuesta.text()
    return (
        json.loads(texto)
        if texto and "json" in respuesta.headers.get("content-type", "")
        else respuesta
    )


def _entrar(contexto, base: str, correo: str, clave: str) -> None:
    _pedir(contexto, base, "POST", "/api/auth/login", {"correo": correo, "contrasena": clave})


def ruta_historial_registrada() -> bool:
    """El historial en PDF es QRX-024; hasta que esté en main, esta ruta puede no existir."""
    from app.main import app

    return any(ruta.endswith("/historial.pdf") for ruta in app.openapi()["paths"])


def correr_caso_axa() -> dict:
    """Recorre los pasos 1 a 6 del caso de referencia (IDEA.md §4), con dos navegadores reales."""
    from playwright.sync_api import expect, sync_playwright

    admin = create_engine(os.environ["DATABASE_URL"])
    d = consultorio_nuevo(admin)
    limpiar_limites_de_prueba(admin)
    url_app, _ = rol_de_la_app(admin)
    base = f"http://localhost:{puerto()}"
    servidor = arrancar_servidor(url_app)
    pasos: list[dict] = []
    obs: dict = {}
    try:
        esperar_servidor(base, servidor)
        with sync_playwright() as pw:
            try:
                navegador = pw.chromium.launch()
            except Exception as error:
                raise NavegadorNoDisponible(
                    "no hay Chromium para Playwright: uv run playwright install chromium"
                ) from error
            celular = navegador.new_context(
                **pw.devices["iPhone 13"], base_url=base, service_workers="block"
            )
            computadora = navegador.new_context(
                viewport={"width": 1280, "height": 800}, base_url=base, service_workers="block"
            )
            try:
                _entrar(computadora, base, d["correo_asistente"], d["clave"])
                bandeja = computadora.new_page()
                bandeja.goto("/#/solicitudes")
                expect(bandeja.get_by_role("heading", name="Solicitudes")).to_be_visible()
                bandeja.evaluate("() => { window.__sin_recargar = true; }")

                # Paso 1 · la paciente llena el formulario en su celular (sin cuenta).
                formulario = celular.new_page()
                formulario.goto(f"/#/formulario-publico/{d['slug']}")
                formulario.get_by_label("Nombre completo").fill("Paciente Ficticia Caso")
                formulario.get_by_label("Teléfono").fill("5550000001")
                formulario.get_by_label("Motivo de la consulta").fill(
                    "Dolor en hipocondrio derecho"
                )
                formulario.get_by_label("Aseguradora").fill("AXA")
                formulario.get_by_label("Acepto el aviso de privacidad", exact=False).check()
                inicio_envio = time.monotonic()
                formulario.get_by_role("button", name="Enviar solicitud").click()
                folio = formulario.get_by_text(re.compile(r"^SOL-\d{6}$")).inner_text()
                expect(formulario.get_by_role("link", name="Abrir WhatsApp")).to_be_visible()
                pasos.append({"paso": 1, "folio": folio, "whatsapp": True})
                # La tarjeta llega a la bandeja sin recargar la página.
                expect(bandeja.get_by_text(folio, exact=True)).to_be_visible(timeout=10_000)
                obs["segundos_hasta_tarjeta"] = round(time.monotonic() - inicio_envio, 2)
                obs["tarjeta_en_bandeja_computadora"] = True
                obs["sin_recargar"] = bandeja.evaluate("() => window.__sin_recargar === true")
                obs["folio"] = folio

                # Paso 2 · la asistente convierte la solicitud en paciente y cita.
                solicitud = next(
                    s for s in _pedir(computadora, base, "GET", "/api/solicitudes")
                    if s["folio"] == folio
                )  # fmt: skip
                paciente = _pedir(computadora, base, "POST", "/api/pacientes", {
                    "nombre": "Paciente Ficticia Caso", "telefono": "5550000001",
                })  # fmt: skip
                manana_10 = (datetime.now(UTC) + timedelta(days=1)).replace(
                    hour=15, minute=0, second=0, microsecond=0
                )
                cita = _pedir(computadora, base, "POST", "/api/citas", {
                    "medico_id": str(d["medico"]), "sede_id": str(d["sede"]),
                    "paciente_id": paciente["id"], "solicitud_id": solicitud["id"],
                    "inicio": manana_10.isoformat(), "fin": (manana_10 + timedelta(minutes=30)).isoformat(),
                    "tipo": "consulta",
                })  # fmt: skip
                pasos.append({"paso": 2, "paciente_id": paciente["id"], "cita_id": cita["id"]})
                # El médico ve la cita desde su celular: lo de la asistente llega a su pantalla.
                _entrar(celular, base, d["correo_medico"], d["clave"])
                citas_medico = _pedir(celular, base, "GET", "/api/citas?" + urlencode({
                    "desde": (manana_10 - timedelta(days=1)).isoformat(), "hasta": (manana_10 + timedelta(days=1)).isoformat(),
                }))  # fmt: skip
                obs["cita_visible_en_celular_medico"] = any(
                    c["id"] == cita["id"] for c in citas_medico
                )

                # Paso 3 · el médico captura la nota a mano (modo degradado sin IA) y firma la receta.
                consulta = _pedir(celular, base, "POST", "/api/consultas", {
                    "paciente_id": paciente["id"], "cita_id": cita["id"],
                    "signos_vitales": {"ta_sistolica": 120, "ta_diastolica": 80, "fc": 78, "peso_kg": "70.00", "talla_cm": "170.0"},
                    "observaciones": "Dolor en hipocondrio derecho de meses de evolución.",
                    "exploracion": "Murphy positivo.",
                    "diagnosticos": ["Colecistitis crónica litiásica"],
                    "plan": "Colecistectomía laparoscópica programada.",
                })  # fmt: skip
                _pedir(celular, base, "POST", f"/api/consultas/{consulta['id']}/firmar")
                receta = _pedir(celular, base, "POST", "/api/recetas", {
                    "consulta_id": consulta["id"],
                    "medicamentos": [{
                        "generico": "Ketorolaco", "presentacion": "Tableta 10 mg", "dosis": "10 mg",
                        "via": "oral", "frecuencia": "cada 8 horas", "duracion": "3 días",
                    }],
                })  # fmt: skip
                pdf = _pedir(celular, base, "GET", f"/api/recetas/{receta['id']}/pdf")
                obs["receta_pdf_bytes"] = len(pdf.body())
                ficha = _pedir(computadora, base, "GET", f"/api/pacientes/{paciente['id']}/ficha")
                obs["consulta_en_ficha_asistente"] = "Colecistitis" in json.dumps(
                    ficha, ensure_ascii=False
                )
                pasos.append({"paso": 3, "consulta_id": consulta["id"], "receta_id": receta["id"]})

                # Paso 4 · el médico registra la cirugía desde el celular; la asistente recibe pendientes.
                caso = _pedir(celular, base, "POST", "/api/cirugias", {
                    "paciente_id": paciente["id"], "procedimiento": "Colecistectomía laparoscópica",
                    "hospital": "Hospital ficticio", "equipo": ["Dr. Ficticio"], "aseguradora": "AXA",
                    "fecha": (datetime.now(UTC) + timedelta(days=3)).replace(hour=9, minute=0, second=0, microsecond=0).isoformat(),
                    "origen": "programada",
                })  # fmt: skip
                pendientes = _pedir(computadora, base, "GET", "/api/pendientes")
                obs["pendientes_axa_en_asistente"] = sum(
                    1 for x in pendientes if "AXA" in x["texto"]
                )
                pasos.append(
                    {
                        "paso": 4,
                        "caso_id": caso["id"],
                        "pendientes": obs["pendientes_axa_en_asistente"],
                    }
                )

                # Paso 5 · la asistente manda la liga; el paciente sube póliza y constancia fiscal.
                liga = _pedir(
                    computadora, base, "POST", "/api/ligas", {"paciente_id": paciente["id"]}
                )
                token = liga["token"]
                documentos = []
                for tipo, nombre in (
                    ("poliza", "poliza.pdf"), ("constancia_fiscal", "constancia.pdf"), ("estudio", "estudio.pdf"),
                ):  # fmt: skip
                    pagina = celular.new_page()
                    pagina.goto(f"/#/liga-paciente/{token}")
                    pagina.locator("#archivo").set_input_files(
                        files=[
                            {"name": nombre, "mimeType": "application/pdf", "buffer": PDF_FICTICIO}
                        ]
                    )
                    pagina.get_by_label("Qué documento es").select_option(tipo)
                    pagina.get_by_label("Acepto el aviso de privacidad de este consultorio").check()
                    pagina.get_by_role("button", name=re.compile("Enviar|Subir")).click()
                    expect(
                        pagina.get_by_text(re.compile("recibid|Gracias", re.IGNORECASE))
                    ).to_be_visible(timeout=10_000)
                    pagina.close()
                documentos = [x["id"] for x in _pedir(computadora, base, "GET", "/api/documentos")]
                obs["documentos_recibidos"] = len(documentos)
                pasos.append({"paso": 5, "documentos": len(documentos)})

                # Paso 5 (cont.) · la asistente confirma los documentos y lleva el trámite de AXA.
                for documento in _pedir(computadora, base, "GET", "/api/documentos"):
                    _pedir(computadora, base, "POST", f"/api/documentos/{documento['id']}/confirmar",
                           {"tipo": documento["tipo"]})  # fmt: skip
                # ADR 0004: el motor de escaneo aún no está elegido, así que ningún archivo queda `limpio`
                # y nada se puede extraer ni descargar. El caso simula el veredicto «limpio» en la base de
                # pruebas, solo para los archivos de este consultorio; el escaneo real queda sin probar.
                with admin.begin() as c:
                    c.execute(
                        text("SELECT set_config('app.consultorio_id', :c, true)"),
                        {"c": str(d["consultorio"])},
                    )
                    c.execute(text("UPDATE archivos SET escaneo = 'limpio' WHERE consultorio_id = :c"),
                              {"c": d["consultorio"]})  # fmt: skip
                obs["escaneo_simulado"] = True
                # Sin proveedor de IA la extracción no propone nada: la asistente captura a mano
                # viendo el documento (modo degradado de IDEA.md §4 paso 5).
                for documento in _pedir(computadora, base, "GET", "/api/documentos"):
                    if documento["tipo"] not in ("poliza", "constancia_fiscal"):
                        continue  # los estudios no se extraen con IA
                    extraccion = _pedir(
                        computadora, base, "POST", f"/api/documentos/{documento['id']}/extraer"
                    )
                    campos = (
                        {"aseguradora": "AXA", "numero_poliza": "FICTICIA-0001"}
                        if documento["tipo"] == "poliza"
                        else {"rfc": "AAA010101AAA", "razon_social": "Paciente Ficticia Caso",
                              "cp": "01000", "regimen": "Sueldos y salarios", "uso_cfdi": "D01"}
                        if documento["tipo"] == "constancia_fiscal" else None
                    )  # fmt: skip
                    if campos:
                        _pedir(computadora, base, "POST", f"/api/extracciones/{extraccion['solicitud_ia_id']}/resolver",
                               {"accion": "aceptar", "campos": campos})  # fmt: skip

                # Paso 6 · cargo de la cirugía, reparto AXA/deducible y pagos.
                cargo = _pedir(computadora, base, "POST", "/api/cargos", {
                    "paciente_id": paciente["id"], "origen_tipo": "cirugia", "origen_id": caso["id"],
                    "lineas": [{"concepto": "Colecistectomía laparoscópica", "cantidad": 1,
                                "precio_centavos": 800000, "responsable": "aseguradora"}],
                })  # fmt: skip
                tramite = _pedir(computadora, base, "POST", "/api/tramites", {
                    "paciente_id": paciente["id"], "caso_id": caso["id"],
                    "aseguradora": "AXA", "modalidad": "pago_directo",
                })  # fmt: skip
                obs["tramite_id"] = tramite["id"]
                obs["checklist_inicial"] = _pedir(
                    computadora, base, "GET", f"/api/tramites/{tramite['id']}/checklist"
                )
                transicion = f"/api/tramites/{tramite['id']}/transiciones"
                _pedir(computadora, base, "POST", transicion, {"a": "documentos_pendientes"})
                _pedir(computadora, base, "POST", transicion, {"a": "enviado", "checklist": {
                    "informe_medico": True, "solicitud_pago_directo": True,
                }})  # fmt: skip
                _pedir(
                    computadora, base, "POST", transicion, {"a": "en_revision", "folio": "AXA-0001"}
                )
                _pedir(computadora, base, "POST", transicion, {
                    "a": "autorizado", "cargo_id": cargo["id"], "autorizado_centavos": 800000,
                    "deducible_centavos": 100000,
                    "coaseguro": {"modo": "monto", "valor": 0},
                })  # fmt: skip
                _pedir(computadora, base, "POST", f"/api/cargos/{cargo['id']}/reparto")
                cargo_repartido = _pedir(computadora, base, "GET", f"/api/cargos/{cargo['id']}")
                linea = {
                    l["componente"]: l["id"] for l in cargo_repartido["lineas"] if l["componente"]
                }
                _pedir(computadora, base, "POST", "/api/pagos", {
                    "paciente_id": paciente["id"], "pagador": "aseguradora", "forma": "transferencia",
                    "monto_centavos": 700000, "referencia": "AXA-DEP-FICTICIO-1",
                    "aplicaciones": [{"linea_id": linea["aseguradora"], "monto_centavos": 700000}],
                }, cabeceras={"Idempotency-Key": str(uuid.uuid4())})  # fmt: skip
                _pedir(celular, base, "POST", "/api/pagos", {
                    "paciente_id": paciente["id"], "pagador": "paciente", "forma": "transferencia",
                    "monto_centavos": 100000, "referencia": "DEDUCIBLE-FICTICIO-1",
                    "aplicaciones": [{"linea_id": linea["deducible"], "monto_centavos": 100000}],
                }, cabeceras={"Idempotency-Key": str(uuid.uuid4())})  # fmt: skip
                saldo = _pedir(computadora, base, "GET", f"/api/cargos/{cargo['id']}")
                obs["saldo_final_centavos"] = saldo["saldo_centavos"]
                hoy = datetime.now(ZoneInfo("America/Mexico_City")).date().isoformat()
                _pedir(
                    computadora,
                    base,
                    "POST",
                    "/api/caja/apertura",
                    {"fondo_centavos": 0, "fecha": hoy},
                )
                corte = _pedir(computadora, base, "POST", "/api/caja/corte", {
                    "fecha": hoy,
                    "contado": [
                        {"forma": forma, "contado_centavos": 800000 if forma == "transferencia" else 0}
                        for forma in ("efectivo", "tarjeta", "transferencia", "cheque")
                    ],
                })  # fmt: skip
                if ruta_historial_registrada():
                    historial = _pedir(
                        celular, base, "GET", f"/api/pacientes/{paciente['id']}/historial.pdf"
                    )
                    obs["historial_pdf"] = historial.body()[:5].decode("latin-1")
                obs["corte_cuadra"] = all(
                    f.get("diferencia_centavos") == 0 for f in corte["formas"]
                )
                pasos.append({"paso": 6, "saldo_centavos": obs["saldo_final_centavos"]})
            finally:
                navegador.close()
    finally:
        detener_servidor(servidor)
        soltar_rol(admin)
    return {"pasos": pasos, "obs": obs}
