"""Pruebas del enrutamiento automático (HU-2.3) y la intención de navegación."""

import pytest

from app.places.directory import seed_directory
from app.rag.engine import build_engine
from app.rag.intent import wants_route


@pytest.fixture
def engine():
    return build_engine()


def test_wants_route_detects_navigation_phrases():
    assert wants_route("¿cómo llego al rectorado?")
    assert wants_route("llévame a la biblioteca")
    assert wants_route("dame la ruta al comedor")


def test_wants_route_ignores_plain_questions():
    assert not wants_route("¿a qué hora abre la biblioteca?")
    assert not wants_route("qué es el rectorado")


def test_navigation_query_sets_draw_route_and_destination(engine):
    result = engine.answer("¿cómo llego al rectorado?")
    assert result.draw_route is True
    assert result.destination is not None
    place = seed_directory().get("rectorado")
    assert result.destination.latitude == place.coordinate.latitude
    assert result.destination.longitude == place.coordinate.longitude


def test_plain_place_query_does_not_draw_route(engine):
    result = engine.answer("¿a qué hora abre la biblioteca?")
    assert result.draw_route is False
    assert result.destination is None
    assert any(loc.id == "biblioteca-central" for loc in result.locations)


def test_out_of_scope_query_has_no_route(engine):
    result = engine.answer("dame una receta de ceviche")
    assert result.draw_route is False
    assert result.destination is None


# --- HU-46: origen y destino ------------------------------------------------------------------

import pytest

from app.knowledge.places import normalize
from app.rag.intent import split_route


def _spans(query, names):
    """Tramos falsos: cada nombre en su posición dentro de la pregunta normalizada."""
    normalized = normalize(query)
    spans = []
    for name in names:
        start = normalized.index(normalize(name))
        spans.append((start, start + len(name), name))
    return sorted(spans)


@pytest.mark.parametrize(
    ("query", "names", "expected"),
    [
        ("Quiero ir desde la biblioteca hasta el comedor", ["biblioteca", "comedor"], ("biblioteca", "comedor")),
        ("¿Cómo llego del comedor a la biblioteca?", ["comedor", "biblioteca"], ("comedor", "biblioteca")),
        ("de la biblioteca al comedor", ["biblioteca", "comedor"], ("biblioteca", "comedor")),
        ("¿Cómo llegar al comedor desde la biblioteca?", ["comedor", "biblioteca"], ("biblioteca", "comedor")),
        ("¿Cómo llego al comedor?", ["comedor"], (None, "comedor")),
        ("Llévame a la biblioteca", ["biblioteca"], (None, "biblioteca")),
        # «de» dentro de un nombre no es un origen sin destino marcado.
        ("¿Dónde queda la cafetería de la facultad?", ["facultad"], (None, None)),
        ("¿Cómo llego a la cafetería de la facultad?", ["cafetería de la facultad"], (None, "cafetería de la facultad")),
        # Sin palabras que lo marquen, el motor decide (como antes).
        ("ruta biblioteca comedor", ["biblioteca", "comedor"], (None, None)),
    ],
)
def test_rf_46_2_split_route(query, names, expected):
    assert split_route(query, _spans(query, names)) == expected


def test_rf_46_2_desde_sin_destino_marcado():
    query = "ruta desde la biblioteca"
    assert split_route(query, _spans(query, ["biblioteca"])) == ("biblioteca", None)


def test_rf_46_2_desde_hasta_con_el_motor(engine):
    result = engine.answer("Quiero ir desde la biblioteca central hasta el comedor")
    assert result.draw_route is True
    assert result.route.origin == "biblioteca-central"
    assert result.route.destination == "comedor-universitario"
    assert [loc.id for loc in result.locations][:2] == ["comedor-universitario", "biblioteca-central"]
    assert 'Toca "Cómo llegar" para ver la ruta desde Biblioteca Central' in result.answer
    assert "hasta Comedor Universitario." in result.answer
    comedor = seed_directory().get("comedor-universitario")
    assert result.destination.latitude == comedor.coordinate.latitude


def test_rf_46_2_del_al_con_el_motor(engine):
    result = engine.answer("¿Cómo llego del comedor a la biblioteca central?")
    assert (result.route.origin, result.route.destination) == ("comedor-universitario", "biblioteca-central")


def test_rf_46_3_un_solo_lugar_es_el_destino(engine):
    result = engine.answer("¿Cómo llego al comedor?")
    assert result.route.origin is None
    assert result.route.destination == "comedor-universitario"
    assert 'Toca "Cómo llegar" para ver la ruta a Comedor Universitario.' in result.answer


def test_rf_46_1_pregunta_por_un_lugar_sin_ruta(engine):
    result = engine.answer("¿Dónde está el comedor?")
    assert result.draw_route is False
    assert result.route is None
    assert "Cómo llegar" not in result.answer


def test_rf_46_5_mismo_lugar_no_tiene_origen(engine):
    result = engine.answer("quiero ir desde el comedor hasta el comedor")
    assert result.route.origin is None
    assert result.route.destination == "comedor-universitario"
