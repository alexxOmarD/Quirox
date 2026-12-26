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
