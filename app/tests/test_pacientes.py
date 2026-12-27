"""Pacientes (QRX-012): alta, edición, búsqueda paginada y aviso de posible duplicado."""

import uuid

import pytest

from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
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


@pytest.fixture
def medico(app_real, datos):
    cliente = cliente_de(app_real)
    assert entrar(cliente, datos["correo_medico"]).status_code == 200
    return cliente


def alta(cliente, **campos):
    return cliente.post("/api/pacientes", json={"nombre": "Ana Ficticia", **campos})


def test_crea_paciente_con_datos_minimos(admin, medico, datos):
    respuesta = alta(medico)
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["nombre"] == "Ana Ficticia"
    assert (
        cuerpo["telefono"] is None and cuerpo["alergias"] == [] and cuerpo["antecedentes"] is None
    )
    # Queda en el consultorio de quien lo crea; nunca se acepta uno en el cuerpo.
    guardado = uno(admin, "SELECT consultorio_id FROM pacientes WHERE id = :i", i=cuerpo["id"])
    assert guardado == datos["consultorio"]
    extra = medico.post("/api/pacientes", json={"nombre": "X", "consultorio_id": str(uuid.uuid4())})
    assert extra.status_code == 422


def test_la_ficha_muestra_alergias_y_antecedentes(medico):
    creado = alta(
        medico, alergias=["Penicilina"], antecedentes="Hipertensión", nacimiento="1980-02-03"
    ).json()
    ficha = medico.get(f"/api/pacientes/{creado['id']}").json()
    assert ficha["alergias"] == ["Penicilina"] and ficha["antecedentes"] == "Hipertensión"
    assert ficha["nacimiento"] == "1980-02-03"


def test_busca_paciente_por_telefono(medico):
    ana = alta(medico, telefono="55 1234 5678").json()
    alta(medico, nombre="Beto Ficticio", telefono="55 9999 0000")

    for consulta in ["5512345678", "1234 5678", "(55) 1234-5678", "34567"]:
        encontrados = medico.get("/api/pacientes", params={"q": consulta}).json()["items"]
        assert [p["id"] for p in encontrados] == [ana["id"]], consulta


def test_busca_paciente_por_nombre_sin_importar_mayusculas_ni_comodines(medico):
    ana = alta(medico, nombre="Ana López Ficticia").json()
    alta(medico, nombre="Beto Ficticio")
    por_nombre = medico.get("/api/pacientes", params={"q": "lópez"}).json()["items"]
    assert [p["id"] for p in por_nombre] == [ana["id"]]
    # `%` y `_` se buscan tal cual, no como comodines.
    assert medico.get("/api/pacientes", params={"q": "%"}).json()["items"] == []
    assert medico.get("/api/pacientes", params={"q": "_"}).json()["items"] == []


def test_avisa_posible_duplicado_por_telefono(admin, medico):
    existente = alta(medico, nombre="Carla Ficticia", telefono="55 1234 5678").json()
    nuevo = f"Carla {uuid.uuid4().hex[:8]}"  # la base persiste entre corridas

    aviso = alta(medico, nombre=nuevo, telefono="+52 (55) 1234-5678")
    assert aviso.status_code == 409
    assert [d["id"] for d in aviso.json()["duplicados"]] == [existente["id"]]
    assert uno(admin, "SELECT count(*) FROM pacientes WHERE nombre = :n", n=nuevo) == 0

    # Quien confirma que es otra persona (un hijo con el teléfono de la madre) lo crea igual.
    confirmado = alta(medico, nombre=nuevo, telefono="5512345678", confirmar_duplicado=True)
    assert confirmado.status_code == 201
    # Sin teléfono no hay nada que comparar.
    assert alta(medico, nombre="Sin teléfono").status_code == 201
    assert alta(medico, nombre="Sin teléfono 2").status_code == 201


def test_el_duplicado_solo_se_busca_en_el_propio_consultorio(admin, medico):
    otro = crear_consultorio(admin)
    with admin.begin() as c:
        insertar(
            c,
            "pacientes",
            consultorio_id=otro["consultorio"],
            nombre="Ajena",
            telefono="5598765432",
        )
    assert alta(medico, telefono="5598765432").status_code == 201


def test_lista_de_pacientes_esta_paginada(medico):
    for letra in "abcde":
        alta(medico, nombre=f"Paciente {letra}")

    primera = medico.get("/api/pacientes", params={"limite": 2}).json()
    assert len(primera["items"]) == 2 and primera["total"] == 6

    vistos = []
    for desplazar in (0, 2, 4):
        pagina = medico.get("/api/pacientes", params={"limite": 2, "desplazar": desplazar}).json()
        vistos += [p["id"] for p in pagina["items"]]
    assert len(vistos) == len(set(vistos)) == 6
    assert medico.get("/api/pacientes", params={"limite": 0}).status_code == 422
    assert medico.get("/api/pacientes", params={"limite": 101}).status_code == 422


def test_edita_paciente_y_el_telefono_nuevo_tambien_avisa(medico):
    ana = alta(medico, telefono="5511111111").json()
    beto = alta(medico, nombre="Beto Ficticio", telefono="5522222222").json()

    editado = medico.patch(f"/api/pacientes/{ana['id']}", json={"alergias": ["Látex"]})
    assert editado.status_code == 200 and editado.json()["alergias"] == ["Látex"]
    assert editado.json()["nombre"] == "Ana Ficticia"  # lo que no se manda no cambia

    choque = medico.patch(f"/api/pacientes/{beto['id']}", json={"telefono": "55 1111 1111"})
    assert choque.status_code == 409
    assert [d["id"] for d in choque.json()["duplicados"]] == [ana["id"]]
    pasa = medico.patch(
        f"/api/pacientes/{beto['id']}",
        json={"telefono": "55 1111 1111", "confirmar_duplicado": True},
    )
    assert pasa.status_code == 200
    # Reenviar su propio teléfono no la hace duplicado de sí misma: solo choca con la otra ficha.
    otra = medico.patch(f"/api/pacientes/{ana['id']}", json={"telefono": "5511111111"})
    assert otra.status_code == 409
    assert [d["id"] for d in otra.json()["duplicados"]] == [beto["id"]]


def test_paciente_de_otro_consultorio_es_404_igual_que_inexistente(admin, medico):
    otro = crear_consultorio(admin)
    ajeno = str(otro["paciente"])
    assert medico.get(f"/api/pacientes/{ajeno}").status_code == 404
    assert medico.patch(f"/api/pacientes/{ajeno}", json={"nombre": "X"}).status_code == 404
    assert medico.get(f"/api/pacientes/{uuid.uuid4()}").status_code == 404
    assert uno(admin, "SELECT nombre FROM pacientes WHERE id = :i", i=otro["paciente"]) != "X"
    lista = medico.get("/api/pacientes", params={"limite": 100}).json()["items"]
    assert ajeno not in [p["id"] for p in lista]


def test_sin_sesion_no_hay_pacientes(app_real):
    anonimo = cliente_de(app_real)
    assert anonimo.get("/api/pacientes").status_code == 401
    assert anonimo.post("/api/pacientes", json={"nombre": "X"}).status_code == 401


def test_el_asistente_tambien_atiende_pacientes(app_real, datos):
    asistente = cliente_de(app_real)
    assert entrar(asistente, datos["correo_asistente"]).status_code == 200
    assert alta(asistente).status_code == 201
    assert asistente.get("/api/pacientes").status_code == 200
