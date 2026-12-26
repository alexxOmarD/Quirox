"""Verificación en dos pasos (spec 001, T1-T5). El reloj siempre se inyecta, nunca se espera."""

import pytest

from app.services import dos_pasos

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
