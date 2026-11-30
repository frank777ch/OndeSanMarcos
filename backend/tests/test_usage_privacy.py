"""Enmascarado y normalización de textos de uso (HU-41)."""

import pytest

from app.usage.privacy import mask_pii, normalize_query


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("mi DNI es 70123456, ¿dónde tramito el carné?", "mi DNI es [número], ¿dónde tramito el carné?"),
        ("llámame al 987 654 321", "llámame al [número]"),
        ("teléfono 01-619-7000", "teléfono [número]"),
        ("escribe a ana.perez+uni@unmsm.edu.pe por favor", "escribe a [correo] por favor"),
        ("código 20231234 y correo x@y.com", "código [número] y correo [correo]"),
    ],
)
def test_rf_41_30_enmascara_datos_personales(raw, expected):
    assert mask_pii(raw) == expected


@pytest.mark.parametrize("raw", ["aula 101", "pabellón 2024", "horario 8 a 20", "123456"])
def test_rf_41_30_no_toca_numeros_cortos(raw):
    assert mask_pii(raw) == raw


def test_rf_41_30_acota_el_largo():
    assert len(mask_pii("a" * 2000)) == 500


def test_rf_41_20_normaliza_para_agrupar():
    assert normalize_query("¿Cuánto cuesta un TAXI a Miraflores?") == "cuanto cuesta un taxi a miraflores"
    assert normalize_query("cuanto  cuesta un taxi a miraflores") == "cuanto cuesta un taxi a miraflores"
