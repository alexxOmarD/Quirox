"""Facturas CFDI: se lee el XML, se coteja contra el cargo y se rechaza lo que no es CFDI (QRX-029).

Todos los CFDI son ficticios: RFC de ejemplo (AAA010101AAA) y folios fiscales inventados.
"""

import uuid

import pytest

from app.routers import facturas as router_facturas
from app.services import almacenamiento, facturas
from app.tests.test_auth import (  # noqa: F401  (fixtures compartidas)
    admin,
    app_real,
    crear_consultorio,
    datos,
    insertar,
    motor_app,
    uno,
)
from app.tests.test_libro import (  # noqa: F401  (fixtures compartidas)
    _entrar,
    asistente,
    cargo_ok,
    caso,
    linea,
    medico,
    nuevo_caso,
)

# ruff: noqa: F811

UUID_FICTICIO = "6f1c2a3e-1111-4a2b-9c3d-000000000001"
PDF = b"%PDF-1.4 factura ficticia"


def cfdi(total="1160.00", uuid_=UUID_FICTICIO, rfc="AAA010101AAA", forma="03", uso="D01") -> bytes:
    """CFDI ficticio mínimo: solo lo que el parser lee."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" Version="4.0" Total="{total}" FormaPago="{forma}" TipoDeComprobante="I">
  <cfdi:Emisor Rfc="BBB010101BBB" Nombre="EMISOR FICTICIO" RegimenFiscal="601"/>
  <cfdi:Receptor Rfc="{rfc}" Nombre="RECEPTOR FICTICIO" UsoCFDI="{uso}"/>
  <cfdi:Complemento>
    <tfd:TimbreFiscalDigital xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital" Version="1.1" UUID="{uuid_}"/>
  </cfdi:Complemento>
</cfdi:Comprobante>
""".encode()


def test_forma_de_pago_es_opcional_en_cfdi_4():
    """Un CFDI PPD no lleva FormaPago: se lee como None y no se inventa."""
    sin_forma = cfdi().replace(b' FormaPago="03"', b"")
    assert facturas.leer_cfdi(sin_forma).forma_pago is None


def test_lee_uuid_y_total_del_xml():
    leido = facturas.leer_cfdi(cfdi(total="1160.00"))
    assert leido.uuid_fiscal == uuid.UUID(UUID_FICTICIO)
    assert leido.total_centavos == 116000
    assert leido.rfc_receptor == "AAA010101AAA"
    assert leido.forma_pago == "03"
    assert leido.uso_cfdi == "D01"


@pytest.mark.parametrize(("texto", "centavos"), [("1160.5", 116050), ("0.01", 1), ("1160", 116000)])
def test_total_se_lee_en_centavos_enteros(texto, centavos):
    leido = facturas.leer_cfdi(cfdi(total=texto))
    assert leido.total_centavos == centavos
    assert type(leido.total_centavos) is int


@pytest.mark.parametrize(
    "xml",
    [
        b"",
        b"<cfdi:Comprobante Version=",  # truncado
        b"<otro_documento/>",  # no es un Comprobante
        cfdi(total="12.345"),  # más de dos decimales
        cfdi(total="-5.00"),  # negativo
        cfdi(uuid_="no-es-un-uuid"),
        cfdi(rfc="ESTO NO ES RFC"),
    ],
)
def test_rechaza_xml_mal_formado(xml):
    with pytest.raises(facturas.CfdiInvalido):
        facturas.leer_cfdi(xml)


def con_dtd(xml: bytes) -> str:
    """El mismo CFDI válido, con un DOCTYPE que define una entidad y el total apunta a ella."""
    cabecera, resto = xml.decode().split("\n", 1)
    dtd = '\n<!DOCTYPE cfdi:Comprobante [<!ENTITY t "1160.00">]>\n'
    return cabecera + dtd + resto.replace('Total="1160.00"', 'Total="&t;"')


@pytest.mark.parametrize("codificacion", ["utf-8", "utf-16"])
def test_rechaza_dtd_aunque_el_cfdi_sea_valido(codificacion):
    texto = con_dtd(cfdi()).replace('encoding="UTF-8"', f'encoding="{codificacion.upper()}"')
    with pytest.raises(facturas.CfdiInvalido, match="DTD"):
        facturas.leer_cfdi(texto.encode(codificacion))


def test_rechaza_xml_mayor_al_limite_aunque_el_cfdi_sea_valido():
    xml = cfdi() + b"\n" * facturas.MAXIMO_XML_BYTES  # solo espacios después del Comprobante
    with pytest.raises(facturas.CfdiInvalido):
        facturas.leer_cfdi(xml)


def test_el_error_no_repite_el_contenido_del_xml():
    with pytest.raises(facturas.CfdiInvalido) as error:
        facturas.leer_cfdi(cfdi(uuid_="no-es-un-uuid", rfc="ZZZ"))
    assert "AAA010101AAA" not in str(error.value)
    assert "no-es-un-uuid" not in str(error.value)


def test_marca_diferencia_entre_factura_y_cargo():
    leido = facturas.leer_cfdi(cfdi(total="1000.00"))
    diferencias = facturas.cotejar(leido, total_cargo=116000, rfc_perfil=None)
    assert [d["campo"] for d in diferencias] == ["total"]
    assert diferencias[0]["cfdi"] == 100000
    assert diferencias[0]["cargo"] == 116000


def test_sin_diferencia_no_marca_nada():
    leido = facturas.leer_cfdi(cfdi(total="1160.00"))
    assert facturas.cotejar(leido, total_cargo=116000, rfc_perfil="AAA010101AAA") == []


def test_rfc_distinto_del_perfil_fiscal_se_marca():
    leido = facturas.leer_cfdi(cfdi(total="1160.00"))
    diferencias = facturas.cotejar(leido, total_cargo=116000, rfc_perfil="CCC010101CCC")
    assert [d["campo"] for d in diferencias] == ["rfc_receptor"]


@pytest.fixture
def subidas(app_real):
    """Almacén y escáner falsos para la API: nada se escribe en disco."""
    almacen, escaner = almacenamiento.AlmacenFake(), almacenamiento.EscanerFake()
    app_real.dependency_overrides[router_facturas.almacen_actual] = lambda: almacen
    app_real.dependency_overrides[router_facturas.escaner_actual] = lambda: escaner
    yield almacen
    app_real.dependency_overrides.pop(router_facturas.almacen_actual, None)
    app_real.dependency_overrides.pop(router_facturas.escaner_actual, None)


def subir(cliente, paciente_id, cargo=None, xml=None, pdf=PDF):
    """Sube el CFDI con la sesión de `cliente`; con cargo, la API lo coteja contra él."""
    campos = {"paciente_id": str(paciente_id)}
    if cargo is not None:
        campos["cargo_id"] = str(cargo)
    archivos = {"xml": ("cfdi.xml", xml or cfdi(), "application/xml")}
    if pdf is not None:
        archivos["pdf"] = ("cfdi.pdf", pdf, "application/pdf")
    return cliente.post("/api/facturas", data=campos, files=archivos)


def test_api_sube_cfdi_y_marca_total_distinto_del_cargo(app_real, datos, asistente, caso, subidas):
    cargo = cargo_ok(asistente, datos, caso, linea(116000))
    respuesta = subir(asistente, datos["paciente"], cargo=cargo["id"], xml=cfdi(total="1000.00"))
    assert respuesta.status_code == 201, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["total_centavos"] == 100000
    assert cuerpo["cargo_total_centavos"] == 116000
    assert [d["campo"] for d in cuerpo["diferencias"]] == ["total"]


def test_api_no_deja_registrar_el_mismo_folio_dos_veces(app_real, datos, asistente, caso, subidas):
    cargo = cargo_ok(asistente, datos, caso, linea(116000))
    assert subir(asistente, datos["paciente"], cargo=cargo["id"]).status_code == 201
    assert subir(asistente, datos["paciente"], cargo=cargo["id"]).status_code == 409


def test_api_rechaza_xml_que_no_es_cfdi(app_real, datos, asistente, subidas):
    respuesta = subir(asistente, datos["paciente"], xml=b"<no_es_cfdi/>")
    assert respuesta.status_code == 422, respuesta.text


def test_api_el_medico_solo_lee_no_sube(app_real, datos, medico, subidas):
    respuesta = subir(medico, datos["paciente"])
    assert respuesta.status_code == 403, respuesta.text


def test_api_factura_de_otro_consultorio_da_404(app_real, admin, datos, asistente, subidas):
    otro = crear_consultorio(admin)
    ajena = subir(
        _entrar(app_real, otro, "asistente"), otro["paciente"], xml=cfdi(uuid_=str(uuid.uuid4()))
    )
    assert ajena.status_code == 201, ajena.text
    respuesta = asistente.get(f"/api/facturas/{ajena.json()['id']}")
    assert respuesta.status_code == 404, respuesta.text


def test_api_cotejo_usa_el_mismo_total_que_el_cargo(app_real, datos, asistente, caso, subidas):
    cargo = cargo_ok(asistente, datos, caso, linea(116000, cantidad=2), linea(1000))
    alta = subir(asistente, datos["paciente"], cargo=cargo["id"], xml=cfdi(total="2330.00"))
    assert alta.status_code == 201, alta.text
    total_endpoint = asistente.get(f"/api/cargos/{cargo['id']}").json()["total_centavos"]
    assert alta.json()["cargo_total_centavos"] == total_endpoint == 233000
    assert alta.json()["diferencias"] == []
    assert alta.json()["uso_cfdi"] == "D01"


def test_api_lectura_devuelve_el_cotejo_y_no_el_uso_cfdi(app_real, datos, asistente, caso, subidas):
    cargo = cargo_ok(asistente, datos, caso, linea(116000))
    alta = subir(asistente, datos["paciente"], cargo=cargo["id"]).json()
    lectura = asistente.get(f"/api/facturas/{alta['id']}")
    assert lectura.status_code == 200, lectura.text
    assert lectura.json()["diferencias"] == []
    assert lectura.json()["uso_cfdi"] is None  # no se guarda: solo el alta lo devuelve


def test_api_paciente_distinto_del_cargo_da_422(app_real, admin, datos, asistente, caso, subidas):
    cargo = cargo_ok(asistente, datos, caso, linea(116000))
    with admin.begin() as c:
        otro = insertar(c, "pacientes", consultorio_id=datos["consultorio"], nombre="Otra Ficticia")
    respuesta = subir(asistente, otro, cargo=cargo["id"])
    assert respuesta.status_code == 422, respuesta.text


def test_api_el_alta_queda_en_la_bitacora_solo_con_ids(app_real, admin, datos, asistente, subidas):
    respuesta = subir(asistente, datos["paciente"])
    assert respuesta.status_code == 201, respuesta.text
    id_factura = respuesta.json()["id"]
    filas = uno(
        admin,
        "SELECT count(*) FROM bitacora WHERE accion = 'factura.registrada' "
        "AND recurso_tipo = 'factura' AND recurso_id = :f AND datos = '{}'::jsonb",
        f=uuid.UUID(id_factura),
    )
    assert filas == 1


def test_api_cargo_de_otro_consultorio_da_404(app_real, admin, datos, asistente, subidas):
    otro = crear_consultorio(admin)
    otra_asistente = _entrar(app_real, otro, "asistente")
    cargo_ajeno = cargo_ok(otra_asistente, otro, nuevo_caso(admin, otro), linea(1000))
    respuesta = subir(asistente, datos["paciente"], cargo=cargo_ajeno["id"])
    assert respuesta.status_code == 404, respuesta.text
