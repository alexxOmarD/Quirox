"""Recetas en PDF con receta frecuente (IDEA.md §4 paso 3; spec 002 X1–X11)."""

import ast
import io
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path

import pytest
from pypdf import PdfReader
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.services import pdf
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

MEDICAMENTO = {
    "generico": "Ketorolaco",
    "presentacion": "Tabletas de 10 mg, caja con 10",
    "dosis": "10 mg",
    "via": "Oral",
    "frecuencia": "Cada 8 horas",
    "duracion": "3 días",
}
OTRO = {
    "generico": "Omeprazol",
    "presentacion": "Cápsulas de 20 mg, caja con 14",
    "dosis": "20 mg",
    "via": "Oral",
    "frecuencia": "Cada 24 horas",
    "duracion": "14 días",
}
EMISOR = {
    "cedula": "1234567",
    "institucion_titulo": "Universidad Ficticia",
}
DOMICILIO = "Calle Ficticia 123, Colonia Centro, Ciudad Ficticia"


def sesion(app_real, correo):
    puerta = cliente_de(app_real)
    assert entrar(puerta, correo).status_code == 200
    return puerta


@pytest.fixture
def perfil(admin, datos):
    """El médico con cédula e institución y el consultorio con domicilio."""
    with admin.begin() as c:
        c.execute(
            text("UPDATE usuarios SET cedula = :c, institucion_titulo = :i, nombre = :n WHERE id = :u"),
            {"c": EMISOR["cedula"], "i": EMISOR["institucion_titulo"], "n": "Dr. Jonathan Ficticio", "u": datos["medico"]},
        )  # fmt: skip
        c.execute(
            text("UPDATE consultorios SET domicilio = :d WHERE id = :c"),
            {"d": DOMICILIO, "c": datos["consultorio"]},
        )
    return datos


@pytest.fixture
def medico(app_real, perfil):
    return sesion(app_real, perfil["correo_medico"])


@pytest.fixture
def asistente(app_real, perfil):
    return sesion(app_real, perfil["correo_asistente"])


@pytest.fixture
def colega(admin, app_real, perfil):
    correo = f"colega-{uuid.uuid4().hex}@ejemplo.test"
    with admin.begin() as c:
        insertar(
            c, "usuarios", consultorio_id=perfil["consultorio"], nombre="Dr. Colega", rol="medico",
            correo=correo, contrasena_hash=HASH, cedula="7654321", institucion_titulo="Otra",
        )  # fmt: skip
    return sesion(app_real, correo)


def nota(cliente, datos) -> dict:
    respuesta = cliente.post("/api/consultas", json={"paciente_id": str(datos["paciente"])})
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def emitir(cliente, consulta: dict, medicamentos=None):
    return cliente.post(
        "/api/recetas",
        json={"consulta_id": consulta["id"], "medicamentos": medicamentos or [MEDICAMENTO]},
    )


def texto_del_pdf(contenido: bytes) -> str:
    lector = PdfReader(io.BytesIO(contenido))
    return "\n".join(p.extract_text() for p in lector.pages)


def plano(texto: str) -> str:
    return re.sub(r"\s+", " ", texto)


def acciones(admin, datos) -> list[str]:
    return uno(
        admin,
        "SELECT coalesce(array_agg(accion ORDER BY creada_en, id), '{}') FROM bitacora "
        "WHERE consultorio_id = :c AND accion LIKE 'receta.%'",
        c=datos["consultorio"],
    )


# --- X1: folio y emisión ------------------------------------------------------------------------


def test_receta_emitida_tiene_folio_unico_por_consultorio(medico, perfil, admin, app_real):
    consulta = nota(medico, perfil)

    primera = emitir(medico, consulta)
    segunda = emitir(medico, consulta, [OTRO])

    assert primera.status_code == 201, primera.text
    assert (primera.json()["folio"], segunda.json()["folio"]) == ("REC-000001", "REC-000002")
    assert primera.json()["estado"] == "emitida" and primera.json()["emitida_en"]
    # Otro consultorio lleva su propia cuenta.
    ajeno = crear_consultorio(admin)
    with admin.begin() as c:
        c.execute(
            text("UPDATE usuarios SET cedula='1', institucion_titulo='U' WHERE id = :u"),
            {"u": ajeno["medico"]},
        )
        c.execute(
            text("UPDATE consultorios SET domicilio='Calle' WHERE id = :c"),
            {"c": ajeno["consultorio"]},
        )
    otro = sesion(app_real, ajeno["correo_medico"])
    assert emitir(otro, nota(otro, ajeno)).json()["folio"] == "REC-000001"


def test_recetas_a_la_vez_no_repiten_folio(medico, perfil, app_real):
    consulta = nota(medico, perfil)
    clientes = [sesion(app_real, perfil["correo_medico"]) for _ in range(5)]

    with ThreadPoolExecutor(5) as pool:
        respuestas = list(pool.map(lambda c: emitir(c, consulta), clientes))

    folios = sorted(r.json()["folio"] for r in respuestas)
    assert [r.status_code for r in respuestas] == [201] * 5
    assert folios == [f"REC-{n:06d}" for n in range(1, 6)]


def test_la_receta_guarda_sus_medicamentos_en_orden(medico, perfil):
    consulta = nota(medico, perfil)

    receta = emitir(medico, consulta, [MEDICAMENTO, OTRO]).json()

    leida = medico.get(f"/api/recetas/{receta['id']}").json()
    assert [m["generico"] for m in leida["medicamentos"]] == ["Ketorolaco", "Omeprazol"]
    assert leida["paciente_nombre"] == "Paciente Ficticia"


def test_receta_de_una_consulta_ajena_o_descartada_se_rechaza(medico, colega, perfil, admin):
    ajena = nota(colega, perfil)
    assert emitir(medico, ajena).status_code in (403, 404)
    propia = nota(medico, perfil)
    medico.post(f"/api/consultas/{propia['id']}/descartar")

    assert emitir(medico, propia).status_code == 409
    assert emitir(medico, {"id": str(uuid.uuid4())}).status_code == 404
    assert (
        uno(
            admin, "SELECT count(*) FROM recetas WHERE consultorio_id = :c", c=perfil["consultorio"]
        )
        == 0
    )


# --- X2: medicamentos completos -----------------------------------------------------------------


def test_receta_sin_dosis_es_rechazada(medico, perfil, admin):
    consulta = nota(medico, perfil)
    sin_dosis = {k: v for k, v in MEDICAMENTO.items() if k != "dosis"}

    respuesta = emitir(medico, consulta, [sin_dosis])

    assert respuesta.status_code == 422
    assert "dosis" in json.dumps(respuesta.json())
    assert (
        uno(
            admin, "SELECT count(*) FROM recetas WHERE consultorio_id = :c", c=perfil["consultorio"]
        )
        == 0
    )


@pytest.mark.parametrize("campo", list(MEDICAMENTO))
def test_cada_campo_del_medicamento_es_obligatorio(medico, perfil, campo):
    consulta = nota(medico, perfil)

    for valor in (None, "", "   "):
        respuesta = emitir(medico, consulta, [{**MEDICAMENTO, campo: valor}])
        assert respuesta.status_code == 422
        assert campo in json.dumps(respuesta.json())


def test_receta_sin_medicamentos_es_rechazada(medico, perfil):
    consulta = nota(medico, perfil)

    assert (
        medico.post(
            "/api/recetas", json={"consulta_id": consulta["id"], "medicamentos": []}
        ).status_code
        == 422
    )
    assert medico.post("/api/recetas", json={"consulta_id": consulta["id"]}).status_code == 422


# --- X3: el PDF ---------------------------------------------------------------------------------


def test_pdf_incluye_cedula_y_datos_del_medico(medico, perfil):
    consulta = nota(medico, perfil)
    receta = emitir(medico, consulta, [MEDICAMENTO, OTRO]).json()

    respuesta = medico.get(f"/api/recetas/{receta['id']}/pdf")

    assert respuesta.status_code == 200
    assert respuesta.content.startswith(b"%PDF-")
    assert respuesta.headers["content-type"] == "application/pdf"
    assert respuesta.headers["content-disposition"].startswith("attachment")
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in respuesta.headers["cache-control"]
    contenido = plano(texto_del_pdf(respuesta.content))
    for esperado in (
        "Dr. Jonathan Ficticio", DOMICILIO, "1234567", "Universidad Ficticia", "REC-000001",
        "Paciente Ficticia", "Ketorolaco", "10 mg", "Tabletas de 10 mg, caja con 10", "Oral",
        "Cada 8 horas", "3 días", "Omeprazol", "Cada 24 horas", "14 días", "Firma",
    ):  # fmt: skip
        assert esperado in contenido, esperado


def test_la_fecha_se_imprime_en_hora_de_mexico(medico, perfil, admin):
    consulta = nota(medico, perfil)
    receta = emitir(medico, consulta).json()
    esperada = uno(
        admin,
        "SELECT to_char(emitida_en AT TIME ZONE 'America/Mexico_City', 'DD/MM/YYYY') "
        "FROM recetas WHERE id = :i",
        i=receta["id"],
    )

    contenido = plano(texto_del_pdf(medico.get(f"/api/recetas/{receta['id']}/pdf").content))

    assert esperada in contenido


def test_el_texto_del_medicamento_no_es_html_ni_carga_archivos(medico, perfil):
    consulta = nota(medico, perfil)
    hostil = {
        **MEDICAMENTO,
        "generico": '<img src="file:///etc/hosts"><b>negrita</b>',
        "dosis": "&lt;x&gt; & más",
    }
    receta = emitir(medico, consulta, [hostil]).json()

    contenido = plano(texto_del_pdf(medico.get(f"/api/recetas/{receta['id']}/pdf").content))

    seguido = re.sub(r"\s+", "", contenido)  # una palabra larga se parte entre líneas
    assert '<imgsrc="file:///etc/hosts"><b>negrita</b>' in seguido  # literal, no se interpretó
    assert "&lt;x&gt;&más" in seguido


def test_el_servicio_de_pdf_no_lee_archivos_ni_urls():
    html = '<html><body><img src="file:///etc/hosts"><img src="http://127.0.0.1:9/x.png"></body></html>'

    contenido = pdf.html_a_pdf(html)  # no debe intentar abrir nada: ni falla ni lee

    assert contenido.startswith(b"%PDF-")


def test_el_servicio_de_pdf_no_incrusta_archivos_locales():
    """Con la política por omisión, un archivo bajo el directorio de trabajo sí se incrustaría."""
    import base64

    from xhtml2pdf import pisa

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=="
    )
    ruta = Path("sonda-pdf.png")
    ruta.write_bytes(png)
    try:
        html = '<html><body><img src="sonda-pdf.png" width="10"><p>x</p></body></html>'
        sin_politica = io.BytesIO()
        pisa.CreatePDF(html, dest=sin_politica)
        imagenes = lambda b: len(re.findall(rb"/Subtype\s*/Image", b))
        assert imagenes(sin_politica.getvalue()) > 0  # la sonda sirve: sin la política sí carga
        assert imagenes(pdf.html_a_pdf(html)) == 0
    finally:
        ruta.unlink(missing_ok=True)


def test_la_politica_de_recursos_niega_disco_y_red():
    assert pdf._POLITICA.allow_remote is False
    assert pdf._POLITICA.base_dir is None
    assert pdf._POLITICA.max_render_seconds == 10
    assert pdf._sin_recursos("file:///etc/hosts", "") == "data:,"


def test_escapa_todo_valor_que_recibe():
    assert (
        pdf.escapar("<script>\"x\" & 'y'</script>")
        == "&lt;script&gt;&quot;x&quot; &amp; &#x27;y&#x27;&lt;/script&gt;"
    )


# --- X4, X5: quién emite y con qué datos --------------------------------------------------------


@pytest.mark.parametrize(
    ("columna", "tabla", "esperado"),
    [
        ("cedula", "usuarios", "cedula"),
        ("institucion_titulo", "usuarios", "institucion"),
        ("domicilio", "consultorios", "domicilio"),
    ],
)
def test_receta_no_se_emite_sin_datos_del_medico(medico, perfil, admin, columna, tabla, esperado):
    consulta = nota(medico, perfil)
    llave = perfil["medico"] if tabla == "usuarios" else perfil["consultorio"]
    with admin.begin() as c:
        c.execute(text(f"UPDATE {tabla} SET {columna} = NULL WHERE id = :i"), {"i": llave})

    respuesta = emitir(medico, consulta)

    assert respuesta.status_code == 422
    assert esperado in respuesta.json()["faltan"]
    assert (
        uno(
            admin, "SELECT count(*) FROM recetas WHERE consultorio_id = :c", c=perfil["consultorio"]
        )
        == 0
    )


def test_cedula_en_blanco_cuenta_como_faltante(medico, perfil, admin):
    consulta = nota(medico, perfil)
    with admin.begin() as c:
        c.execute(text("UPDATE usuarios SET cedula = '  ' WHERE id = :i"), {"i": perfil["medico"]})

    assert "cedula" in emitir(medico, consulta).json()["faltan"]


def test_asistente_no_emite_recetas(medico, asistente, perfil, admin):
    consulta = nota(medico, perfil)

    respuesta = emitir(asistente, consulta)

    assert respuesta.status_code == 403
    assert (
        uno(
            admin, "SELECT count(*) FROM recetas WHERE consultorio_id = :c", c=perfil["consultorio"]
        )
        == 0
    )


def test_la_asistente_puede_leer_e_imprimir_la_receta(medico, asistente, perfil):
    receta = emitir(medico, nota(medico, perfil)).json()

    assert asistente.get(f"/api/recetas/{receta['id']}").status_code == 200
    assert asistente.get(f"/api/recetas/{receta['id']}/pdf").status_code == 200
    assert (
        asistente.post(f"/api/recetas/{receta['id']}/cancelar", json={"motivo": "x"}).status_code
        == 403
    )


def test_sin_sesion_no_hay_recetas(app_real):
    cliente = cliente_de(app_real)

    assert cliente.post("/api/recetas", json={}).status_code == 401
    assert cliente.get(f"/api/recetas/{uuid.uuid4()}/pdf").status_code == 401


# --- X6: una receta emitida no se edita ---------------------------------------------------------


def test_receta_emitida_no_se_edita(medico, perfil, admin):
    receta = emitir(medico, nota(medico, perfil)).json()

    # Ni la API ofrece cambiarla ...
    for metodo in (medico.put, medico.patch):
        assert metodo(
            f"/api/recetas/{receta['id']}", json={"medicamentos": [OTRO]}
        ).status_code in (404, 405)
    assert medico.delete(f"/api/recetas/{receta['id']}").status_code in (404, 405)
    # ... ni la base permite tocar sus medicamentos.
    with pytest.raises(DBAPIError), admin.begin() as c:
        c.execute(
            text("UPDATE receta_medicamentos SET dosis = '1 kg' WHERE receta_id = :r"),
            {"r": receta["id"]},
        )
    assert medico.get(f"/api/recetas/{receta['id']}").json()["medicamentos"][0]["dosis"] == "10 mg"


def test_cancelar_receta_conserva_folio_y_motivo(medico, perfil):
    receta = emitir(medico, nota(medico, perfil)).json()

    respuesta = medico.post(
        f"/api/recetas/{receta['id']}/cancelar", json={"motivo": "Dosis equivocada"}
    )

    assert respuesta.status_code == 200, respuesta.text
    leida = medico.get(f"/api/recetas/{receta['id']}").json()
    assert (leida["estado"], leida["folio"], leida["motivo_cancelacion"]) == (
        "cancelada",
        "REC-000001",
        "Dosis equivocada",
    )
    assert leida["cancelada_en"]
    # Se corrige emitiendo otra, con folio nuevo; la cancelada sigue imprimible y se nota.
    assert emitir(medico, {"id": receta["consulta_id"]}).json()["folio"] == "REC-000002"
    assert "CANCELADA" in plano(
        texto_del_pdf(medico.get(f"/api/recetas/{receta['id']}/pdf").content)
    )


def test_cancelar_pide_motivo_y_solo_una_vez(medico, colega, perfil):
    receta = emitir(medico, nota(medico, perfil)).json()
    cancelar = f"/api/recetas/{receta['id']}/cancelar"

    assert medico.post(cancelar, json={"motivo": "  "}).status_code == 422
    assert medico.post(cancelar, json={}).status_code == 422
    assert colega.post(cancelar, json={"motivo": "No es mía"}).status_code in (403, 404)
    assert medico.post(cancelar, json={"motivo": "Error"}).status_code == 200
    assert medico.post(cancelar, json={"motivo": "Otra vez"}).status_code == 409
    assert medico.get(f"/api/recetas/{receta['id']}").json()["motivo_cancelacion"] == "Error"


# --- X7: la reimpresión es la de la emisión -----------------------------------------------------


def test_reimpresion_usa_los_datos_de_la_emision(medico, perfil, admin):
    receta = emitir(medico, nota(medico, perfil)).json()
    antes = plano(texto_del_pdf(medico.get(f"/api/recetas/{receta['id']}/pdf").content))
    with admin.begin() as c:
        c.execute(
            text(
                "UPDATE usuarios SET nombre='Dr. Otro Nombre', cedula='9999999', institucion_titulo='Otra U' WHERE id = :u"
            ),
            {"u": perfil["medico"]},
        )
        c.execute(
            text("UPDATE consultorios SET domicilio='Otro domicilio 9' WHERE id = :c"),
            {"c": perfil["consultorio"]},
        )
        c.execute(
            text("UPDATE pacientes SET nombre='Nombre Cambiado' WHERE id = :p"),
            {"p": perfil["paciente"]},
        )

    despues = plano(texto_del_pdf(medico.get(f"/api/recetas/{receta['id']}/pdf").content))

    assert despues == antes  # el contenido, no los bytes: el PDF lleva su fecha de creación
    assert "Dr. Jonathan Ficticio" in despues and "9999999" not in despues
    assert "Paciente Ficticia" in despues and "Nombre Cambiado" not in despues


# --- X8: recetas frecuentes ---------------------------------------------------------------------


def test_receta_frecuente_precarga_medicamentos(medico, perfil):
    creada = medico.post(
        "/api/recetas-frecuentes",
        json={"nombre": "Colecistectomía", "medicamentos": [MEDICAMENTO, OTRO]},
    )
    assert creada.status_code == 201, creada.text

    lista = medico.get("/api/recetas-frecuentes").json()
    precarga = medico.get(f"/api/recetas-frecuentes/{creada.json()['id']}").json()

    assert [f["nombre"] for f in lista] == ["Colecistectomía"]
    assert precarga["medicamentos"] == [MEDICAMENTO, OTRO]
    # Lo precargado se emite tal cual, o editado antes de emitir.
    consulta = nota(medico, perfil)
    editado = [{**precarga["medicamentos"][0], "dosis": "20 mg"}]
    emitida = emitir(medico, consulta, editado).json()
    leida = medico.get(f"/api/recetas/{emitida['id']}").json()
    assert leida["medicamentos"][0]["dosis"] == "20 mg"


def test_editar_receta_frecuente_no_cambia_emitidas(medico, perfil):
    frecuente = medico.post(
        "/api/recetas-frecuentes", json={"nombre": "Base", "medicamentos": [MEDICAMENTO]}
    ).json()
    emitida = emitir(
        medico,
        nota(medico, perfil),
        medico.get(f"/api/recetas-frecuentes/{frecuente['id']}").json()["medicamentos"],
    ).json()

    cambio = medico.put(
        f"/api/recetas-frecuentes/{frecuente['id']}",
        json={"nombre": "Base", "medicamentos": [OTRO]},
    )
    borrado = medico.delete(f"/api/recetas-frecuentes/{frecuente['id']}")

    assert cambio.status_code == 200 and borrado.status_code == 204
    assert (
        medico.get(f"/api/recetas/{emitida['id']}").json()["medicamentos"][0]["generico"]
        == "Ketorolaco"
    )
    assert medico.get("/api/recetas-frecuentes").json() == []


def test_recetas_frecuentes_son_del_medico_que_las_crea(medico, colega, asistente, perfil):
    propia = medico.post(
        "/api/recetas-frecuentes", json={"nombre": "Mía", "medicamentos": [MEDICAMENTO]}
    ).json()

    assert colega.get("/api/recetas-frecuentes").json() == []
    assert colega.get(f"/api/recetas-frecuentes/{propia['id']}").status_code == 404
    assert (
        colega.put(
            f"/api/recetas-frecuentes/{propia['id']}", json={"nombre": "x", "medicamentos": [OTRO]}
        ).status_code
        == 404
    )
    assert colega.delete(f"/api/recetas-frecuentes/{propia['id']}").status_code == 404
    assert (
        asistente.post(
            "/api/recetas-frecuentes", json={"nombre": "x", "medicamentos": [MEDICAMENTO]}
        ).status_code
        == 403
    )


def test_la_receta_frecuente_exige_medicamentos_completos_y_nombre_unico(medico):
    incompleto = {k: v for k, v in MEDICAMENTO.items() if k != "via"}

    assert (
        medico.post(
            "/api/recetas-frecuentes", json={"nombre": "X", "medicamentos": [incompleto]}
        ).status_code
        == 422
    )
    assert (
        medico.post("/api/recetas-frecuentes", json={"nombre": "X", "medicamentos": []}).status_code
        == 422
    )
    assert (
        medico.post(
            "/api/recetas-frecuentes", json={"nombre": "Y", "medicamentos": [MEDICAMENTO]}
        ).status_code
        == 201
    )
    assert (
        medico.post(
            "/api/recetas-frecuentes", json={"nombre": "Y", "medicamentos": [OTRO]}
        ).status_code
        == 409
    )


# --- X9: nada de IA en la receta ----------------------------------------------------------------


def test_receta_no_importa_proveedores_de_ia():
    prohibidos = {
        "app.services.proveedores_ia",
        "app.services.dictado",
        "app.routers.dictado",
        "anthropic",
    }
    raiz = Path(__file__).resolve().parents[2]
    for ruta in ("app/routers/recetas.py", "app/services/recetas.py", "app/services/pdf.py"):
        arbol = ast.parse((raiz / ruta).read_text())
        importados = set()
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                importados |= {a.name for a in nodo.names}
            elif isinstance(nodo, ast.ImportFrom) and nodo.module:
                importados.add(nodo.module)
                importados |= {f"{nodo.module}.{a.name}" for a in nodo.names}
        assert not importados & prohibidos, (ruta, importados & prohibidos)


# --- X11: bitácora ------------------------------------------------------------------------------


def test_receta_queda_en_bitacora(medico, perfil, admin):
    receta = emitir(medico, nota(medico, perfil)).json()
    medico.get(f"/api/recetas/{receta['id']}/pdf")
    medico.post(f"/api/recetas/{receta['id']}/cancelar", json={"motivo": "Error de dosis"})

    assert acciones(admin, perfil) == ["receta.emitida", "receta.descargada", "receta.cancelada"]
    datos_bitacora = uno(
        admin,
        "SELECT coalesce(json_agg(datos), '[]') FROM bitacora WHERE consultorio_id = :c AND accion LIKE 'receta.%'",
        c=perfil["consultorio"],
    )
    visto = json.dumps(datos_bitacora).lower()
    for dato_clinico in ("ketorolaco", "error de dosis", "paciente ficticia"):
        assert dato_clinico not in visto


# --- Vista previa y aislamiento -----------------------------------------------------------------


def test_la_vista_previa_no_emite_nada(medico, perfil, admin):
    consulta = nota(medico, perfil)

    previa = medico.post(
        "/api/recetas/vista-previa",
        json={"consulta_id": consulta["id"], "medicamentos": [MEDICAMENTO]},
    )

    assert previa.status_code == 200, previa.text
    cuerpo = previa.json()
    assert cuerpo["emisor"]["cedula"] == "1234567" and cuerpo["emisor"]["domicilio"] == DOMICILIO
    assert cuerpo["paciente"]["nombre"] == "Paciente Ficticia" and cuerpo["folio"] is None
    assert (
        uno(
            admin, "SELECT count(*) FROM recetas WHERE consultorio_id = :c", c=perfil["consultorio"]
        )
        == 0
    )


def test_la_vista_previa_tambien_exige_los_datos_del_medico(medico, perfil, admin):
    consulta = nota(medico, perfil)
    with admin.begin() as c:
        c.execute(text("UPDATE usuarios SET cedula = NULL WHERE id = :i"), {"i": perfil["medico"]})

    previa = medico.post(
        "/api/recetas/vista-previa",
        json={"consulta_id": consulta["id"], "medicamentos": [MEDICAMENTO]},
    )

    assert previa.status_code == 422 and "cedula" in previa.json()["faltan"]


def test_otro_consultorio_no_ve_ni_descarga_la_receta(app_real, medico, perfil, admin):
    receta = emitir(medico, nota(medico, perfil)).json()
    ajeno = crear_consultorio(admin)
    otro = sesion(app_real, ajeno["correo_medico"])

    assert otro.get(f"/api/recetas/{receta['id']}").status_code == 404
    assert otro.get(f"/api/recetas/{receta['id']}/pdf").status_code == 404
    assert (
        otro.post(f"/api/recetas/{receta['id']}/cancelar", json={"motivo": "x"}).status_code == 404
    )
    assert otro.get("/api/recetas").json() == []


def test_listar_recetas_de_una_consulta(medico, perfil):
    consulta = nota(medico, perfil)
    otra = nota(medico, perfil)
    emitir(medico, consulta)
    emitir(medico, otra)

    lista = medico.get(f"/api/recetas?consulta_id={consulta['id']}").json()

    assert [r["folio"] for r in lista] == ["REC-000001"]


def test_logs_no_contienen_datos_de_salud(medico, perfil, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    hostil = {**MEDICAMENTO, "generico": '<img src="file:///etc/hosts"> Ketorolaco secreto'}
    receta = emitir(medico, nota(medico, perfil), [hostil]).json()

    medico.get(f"/api/recetas/{receta['id']}/pdf")

    registro = caplog.text.lower()
    for dato in ("ketorolaco", "paciente ficticia", "1234567", "etc/hosts"):
        assert dato not in registro


def test_fallo_del_pdf_responde_503_sin_texto(medico, perfil, monkeypatch):
    receta = emitir(medico, nota(medico, perfil)).json()

    def roto(_):
        raise pdf.PdfFallido

    monkeypatch.setattr(pdf, "html_a_pdf", roto)

    respuesta = medico.get(f"/api/recetas/{receta['id']}/pdf")

    assert respuesta.status_code == 503
    assert "Ketorolaco" not in respuesta.text


def _solapes(contenido: bytes) -> list[tuple]:
    """Fragmentos de texto de la misma línea cuyo ancho aproximado pisa al siguiente."""
    from collections import defaultdict

    por_linea = defaultdict(list)
    for n, pagina in enumerate(PdfReader(io.BytesIO(contenido)).pages):

        def visita(texto, cm, tm, fd, fs, n=n):
            if texto.strip():
                x = tm[4] * cm[0] + cm[4]
                tam = (fs or 1) * abs(tm[0] * cm[0] or cm[0])
                por_linea[(n, round(tm[5] * cm[3] + cm[5]))].append(
                    (x, x + len(texto.rstrip("\n")) * tam * 0.5, texto.strip())
                )

        pagina.extract_text(visitor_text=visita)
    malos = []
    for linea, tramos in por_linea.items():
        tramos.sort()
        malos += [
            (linea, a[2], b[2])
            for a, b in pairwise(tramos)
            if a[1] > b[0] + 1 and abs(a[0] - b[0]) > 1
        ]
    return malos


def test_valores_largos_no_se_encimen_en_la_hoja(medico, perfil):
    consulta = nota(medico, perfil)
    largos = [
        {
            **MEDICAMENTO,
            "generico": "Trimetoprima/sulfametoxazol",
            "via": "Intramuscular",
            "frecuencia": "Cada 12 horas",
        },
        {**OTRO, "via": "Subcutánea", "presentacion": "Suspensión inyectable de 500 mg"},
    ]
    receta = emitir(medico, consulta, largos).json()

    contenido = medico.get(f"/api/recetas/{receta['id']}/pdf").content

    assert _solapes(contenido) == []


def test_cada_hoja_lleva_folio_y_paciente(medico, perfil):
    consulta = nota(medico, perfil)
    muchos = [
        {**MEDICAMENTO, "generico": f"Medicamento {i}", "presentacion": "x " * 40}
        for i in range(30)
    ]
    receta = emitir(medico, consulta, muchos).json()

    lector = PdfReader(io.BytesIO(medico.get(f"/api/recetas/{receta['id']}/pdf").content))

    assert len(lector.pages) >= 2
    for pagina in lector.pages:
        assert "REC-000001" in plano(pagina.extract_text()) and "Paciente Ficticia" in plano(
            pagina.extract_text()
        )


# --- Reintento seguro: Idempotency-Key ----------------------------------------------------------


def emitir_con_llave(cliente, consulta: dict, llave, medicamentos=None):
    return cliente.post(
        "/api/recetas",
        json={"consulta_id": consulta["id"], "medicamentos": medicamentos or [MEDICAMENTO]},
        headers={"Idempotency-Key": str(llave)},
    )


def test_reintentar_con_la_misma_llave_no_crea_otra_receta(medico, perfil, admin):
    consulta = nota(medico, perfil)
    llave = uuid.uuid4()

    primera = emitir_con_llave(medico, consulta, llave)
    repetida = emitir_con_llave(medico, consulta, llave)

    assert primera.status_code == 201 and repetida.status_code == 200
    assert repetida.json() == primera.json()
    assert (
        uno(
            admin, "SELECT count(*) FROM recetas WHERE consultorio_id = :c", c=perfil["consultorio"]
        )
        == 1
    )
    assert acciones(admin, perfil) == ["receta.emitida"]


def test_la_misma_llave_con_otros_medicamentos_es_conflicto(medico, perfil, admin):
    consulta = nota(medico, perfil)
    llave = uuid.uuid4()
    emitir_con_llave(medico, consulta, llave)

    otra = emitir_con_llave(medico, consulta, llave, [OTRO])

    assert otra.status_code == 409
    assert (
        uno(
            admin, "SELECT count(*) FROM recetas WHERE consultorio_id = :c", c=perfil["consultorio"]
        )
        == 1
    )


def test_llaves_distintas_dan_recetas_distintas(medico, perfil):
    consulta = nota(medico, perfil)

    a = emitir_con_llave(medico, consulta, uuid.uuid4())
    b = emitir_con_llave(medico, consulta, uuid.uuid4())

    assert (a.json()["folio"], b.json()["folio"]) == ("REC-000001", "REC-000002")


def test_llave_que_no_es_uuid_se_rechaza(medico, perfil):
    consulta = nota(medico, perfil)

    respuesta = emitir_con_llave(medico, consulta, "no-es-uuid")

    assert respuesta.status_code == 400


def test_dos_reintentos_a_la_vez_crean_una_sola_receta(medico, perfil, app_real, admin):
    consulta = nota(medico, perfil)
    llave = uuid.uuid4()
    clientes = [sesion(app_real, perfil["correo_medico"]) for _ in range(4)]

    with ThreadPoolExecutor(4) as pool:
        respuestas = list(pool.map(lambda c: emitir_con_llave(c, consulta, llave), clientes))

    assert sorted(r.status_code for r in respuestas) == [200, 200, 200, 201]
    assert len({r.json()["folio"] for r in respuestas}) == 1
    assert (
        uno(
            admin, "SELECT count(*) FROM recetas WHERE consultorio_id = :c", c=perfil["consultorio"]
        )
        == 1
    )


def test_la_llave_de_otro_consultorio_no_se_ve(app_real, medico, perfil, admin):
    llave = uuid.uuid4()
    emitir_con_llave(medico, nota(medico, perfil), llave)
    ajeno = crear_consultorio(admin)
    with admin.begin() as c:
        c.execute(
            text("UPDATE usuarios SET cedula='1', institucion_titulo='U' WHERE id = :u"),
            {"u": ajeno["medico"]},
        )
        c.execute(
            text("UPDATE consultorios SET domicilio='Calle' WHERE id = :c"),
            {"c": ajeno["consultorio"]},
        )
    otro = sesion(app_real, ajeno["correo_medico"])

    respuesta = emitir_con_llave(otro, nota(otro, ajeno), llave)

    assert respuesta.status_code == 201 and respuesta.json()["folio"] == "REC-000001"


# --- Cantidades y unidades no se parten ---------------------------------------------------------


def test_dosis_y_cantidades_no_se_parten_en_el_pdf(medico, perfil):
    consulta = nota(medico, perfil)
    largos = [
        {
            **MEDICAMENTO,
            "dosis": "Una dosis 12.5 mg",
            "presentacion": "Jeringa prellenada 40 mg/0.4 mL",
        },
        {
            **OTRO,
            "dosis": "40 mg/0.4 mL",
            "generico": "Trimetoprima/sulfametoxazol",
            "via": "Intramuscular",
        },
    ]
    receta = emitir(medico, consulta, largos).json()

    contenido = medico.get(f"/api/recetas/{receta['id']}/pdf").content

    texto = plano(texto_del_pdf(contenido))
    assert "12.5 mg" in texto and "40 mg/0.4 mL" in texto
    assert _solapes(contenido) == []


def test_partir_palabras_solo_corta_las_largas_sin_digitos():
    assert pdf.partir_palabras("Una dosis 12.5 mg") == "Una dosis 12.5 mg"
    assert pdf.partir_palabras("40 mg/0.4 mL") == "40 mg/0.4 mL"
    assert pdf.partir_palabras("Trimetoprima/sulfametoxazol") == "Trimetoprima/ sulfametoxazol"
    largo = "a" * 40
    partes = pdf.partir_palabras(largo).split(" ")
    assert "".join(partes) == largo and all(len(p) <= 16 for p in partes)
    assert (
        pdf.partir_palabras("x" * 5 + "1" + "y" * 40) == "x" * 5 + "1" + "y" * 40
    )  # con dígitos: intacta
