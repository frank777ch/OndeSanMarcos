"""Motor RAG: orquesta el pipeline completo de una consulta.

Pasos:
  0. Seguimiento — con la conversación abierta, la pregunta se convierte en una que se entiende
     sola (HU-42). El resto del pipeline usa esa pregunta.
  1. Guardrails  — ¿la consulta es del dominio UNMSM? Por palabras (vocabulario, raíces, lugares)
     o, si no las tiene, porque la búsqueda encuentra algo claramente parecido (HU-45).
  2. Recuperación — fragmentos más relevantes del corpus (top-k por coseno).
  3. Detección de lugares — por palabras clave de la consulta y por los
     documentos recuperados (para las tarjetas "Ver en mapa" del frontend).
  4. Generación  — el LLM redacta la respuesta anclada al contexto.
  5. Respuesta   — `ChatResponse { answer, locations }`, el contrato del chat.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Literal

from app.config import Settings, get_settings
from app.knowledge.places import CampusPlace
from app.places.directory import PlaceDirectory, get_place_directory, seed_directory
from app.rag import guardrails
from app.rag.intent import split_route, wants_route
from app.rag.followup import OFF_TOPIC, resolve_question
from app.rag.llm import LLMProvider, Turn
from app.rag.providers import build_llm_provider, build_retriever
from app.rag.retriever import RetrievedChunk, SupportsRetrieve
from app.schemas.chat import ChatResponse, Coordinate, LocationResult, RouteInfo

Outcome = Literal["answered", "no_info", "out_of_scope"]

# Tarjetas de lugar por respuesta, como mucho (RF-44.8).
MAX_PLACES = 6

NO_INFO_MESSAGE = (
    "No tengo esa información oficial sobre el campus. Puedes preguntarme por "
    "lugares como el Rectorado, la Biblioteca Central o el Comedor Universitario."
)


@dataclass(frozen=True)
class EngineAnswer:
    """Respuesta del motor con lo que necesita el registro de uso (HU-41, HU-42)."""

    response: ChatResponse
    outcome: Outcome
    understood: str | None = None
    """La pregunta tal como se entendió con la conversación; `None` si no cambió (RF-42.14)."""


@dataclass(frozen=True)
class Prepared:
    """Consulta lista para redactar (HU-43). Con `early`, la respuesta ya está decidida sin LLM."""

    query: str
    understood: str | None
    history: Sequence[Turn]
    contexts: list[str] = field(default_factory=list)
    places: list[CampusPlace] = field(default_factory=list)
    """Lugares de la consulta: `question_places` y luego `top_place`."""
    question_places: list[CampusPlace] = field(default_factory=list)
    top_place: CampusPlace | None = None
    """El lugar del documento más relevante, si la consulta no lo nombra."""
    draw_route: bool = False
    route_origin: CampusPlace | None = None
    """Lugar de partida que nombra la pregunta de ruta (HU-46)."""
    route_destination: CampusPlace | None = None
    """Destino de la ruta; con `draw_route` siempre tiene valor."""
    early: EngineAnswer | None = None


class RAGEngine:
    """Coordina recuperación y generación para responder consultas del chat."""

    def __init__(
        self,
        retriever: SupportsRetrieve,
        llm: LLMProvider,
        *,
        top_k: int = 4,
        score_threshold: float = 0.55,
        admit_threshold: float | None = None,
        places: PlaceDirectory | None = None,
    ) -> None:
        self._retriever = retriever
        self._llm = llm
        self._places = places if places is not None else seed_directory()
        self._top_k = top_k
        self._score_threshold = score_threshold
        # Admitir no puede ser más laxo que responder (RF-45.4). Sin valor, solo se admite por palabras
        # o con un fragmento sobre el umbral de relevancia.
        self._admit_threshold = max(admit_threshold or score_threshold, score_threshold)

    def answer(self, query: str, history: Sequence[Turn] = ()) -> ChatResponse:
        """Responde una consulta siguiendo el pipeline RAG."""
        return self.answer_with_outcome(query, history).response

    def answer_with_outcome(self, original: str, history: Sequence[Turn] = ()) -> EngineAnswer:
        """Como `answer`, más el resultado y la pregunta entendida para el registro de uso."""
        prepared = self.prepare(original, history)
        if prepared.early is not None:
            return prepared.early
        return self.finish(prepared, self._llm.generate(prepared.query, prepared.contexts, prepared.history))

    def generate_stream(self, prepared: Prepared) -> Iterator[str]:
        """Trozos del texto que redacta el LLM para una consulta preparada (HU-43)."""
        return self._llm.generate_stream(prepared.query, prepared.contexts, prepared.history)

    def prepare(self, original: str, history: Sequence[Turn] = ()) -> Prepared:
        """Todo lo previo a redactar: seguimiento, guardrails, búsqueda y lugares (HU-43).

        Los errores de configuración o de base vacía (`RagProviderError`) salen de aquí, antes de
        empezar a responder por partes (RF-43.15). Si la respuesta no necesita al LLM, queda en
        `early`.
        """
        resolved = resolve_question(original, history, self._places, self._llm)
        if resolved is OFF_TOPIC:
            # Con la conversación, el LLM vio que la pregunta no es de la universidad (HU-45): se
            # declina sin buscar ni redactar.
            response = ChatResponse(answer=guardrails.OUT_OF_SCOPE_MESSAGE, locations=[])
            return Prepared(original, None, history, early=EngineAnswer(response, "out_of_scope", None))
        query = str(resolved)
        understood = query if query != original else None

        def early(response: ChatResponse, outcome: Outcome) -> Prepared:
            return Prepared(query, understood, history, early=EngineAnswer(response, outcome, understood))

        # Un lugar publicado que la consulta nombra es del dominio aunque su nombre no esté en el
        # vocabulario de los guardrails (RF-29.14). Se evalúa la pregunta entendida (RF-42.5).
        verdict = guardrails.check(query)
        lexical = verdict.allowed or bool(self._places.find(query))

        chunks = self._retriever.retrieve(query, self._top_k)
        # Los fragmentos de un lugar despublicado no se usan (RF-29.13).
        published = self._places.published_slugs()
        valid = [c for c in chunks if c.document.place_id is None or c.document.place_id in published]
        # Sin palabras del campus, la pregunta se admite si la información oficial tiene algo
        # claramente parecido (HU-45, RF-45.2); si no, se declina como antes (RF-45.3). La misma
        # búsqueda sirve para responder (RF-45.9).
        if not lexical and not any(c.score >= self._admit_threshold for c in valid):
            return early(ChatResponse(answer=guardrails.OUT_OF_SCOPE_MESSAGE, locations=[]), "out_of_scope")
        relevant = [c for c in valid if c.score >= self._score_threshold]
        question_places, top_place = self._detect_places(query, relevant)
        places = [*question_places, *([top_place] if top_place else [])]

        if not relevant and not places:
            return early(ChatResponse(answer=NO_INFO_MESSAGE, locations=[]), "no_info")

        route_origin, route_destination = (
            self._route_ends(query, question_places, places) if places and wants_route(query) else (None, None)
        )

        prepared = Prepared(
            query,
            understood,
            history,
            contexts=[chunk.document.text for chunk in relevant],
            places=places,
            question_places=question_places,
            top_place=top_place,
            draw_route=route_destination is not None,
            route_origin=route_origin,
            route_destination=route_destination,
        )
        if not prepared.contexts:
            # Lugares sin texto en el corpus: la respuesta se compone sin LLM.
            return replace(prepared, early=self.finish(prepared, ""))
        return prepared

    def finish(self, prepared: Prepared, body: str) -> EngineAnswer:
        """La respuesta final a partir del texto del LLM: invitación al mapa, lugares y ruta."""
        body = body.strip()
        places, draw_route = self._answer_places(prepared, body), prepared.draw_route
        route = (prepared.route_origin, prepared.route_destination) if draw_route else None
        answer_text = self._compose(body, places, route)

        locations = [
            LocationResult(id=place.id, name=place.name, schedule=place.schedule or None)
            for place in places
        ]
        target = prepared.route_destination
        destination = (
            Coordinate(latitude=target.coordinate.latitude, longitude=target.coordinate.longitude)
            if draw_route and target
            else None
        )
        return EngineAnswer(
            ChatResponse(
                answer=answer_text,
                locations=locations,
                draw_route=draw_route,
                destination=destination,
                route=(
                    RouteInfo(
                        origin=prepared.route_origin.id if prepared.route_origin else None,
                        destination=target.id,
                    )
                    if draw_route and target
                    else None
                ),
            ),
            "answered",
            prepared.understood,
        )

    def _detect_places(
        self, query: str, chunks: list[RetrievedChunk]
    ) -> tuple[list[CampusPlace], CampusPlace | None]:
        """Lugares de la consulta: los que nombra y el del documento más relevante.

        `chunks` viene ordenado por puntaje descendente. Señal fuerte: lugares que
        la consulta nombra por palabra clave (`find`). Señal de recuperación:
        **solo** el lugar del documento más relevante (`chunks[0]`). Se evita un
        umbral relativo porque no discrimina con embeddings densos (las
        similitudes quedan altas y comprimidas). Los lugares que nombra la
        respuesta se suman al redactar (`finish`, HU-44).
        """
        named = self._places.find(query)
        top: CampusPlace | None = None
        if chunks and chunks[0].document.place_id:
            candidate = self._places.get(chunks[0].document.place_id)
            if candidate is not None and candidate not in named:
                top = candidate
        return named, top

    def _route_ends(
        self, query: str, question_places: list[CampusPlace], places: list[CampusPlace]
    ) -> tuple[CampusPlace | None, CampusPlace]:
        """Origen y destino de una pregunta de ruta (HU-46, RF-46.2/46.3/46.5).

        Una mención ambigua se resuelve con el primero de sus lugares que la pregunta nombra
        (`find`). Sin destino marcado, el primer lugar de la consulta, como antes.
        """
        def pick(candidates: list[CampusPlace] | None) -> CampusPlace | None:
            if not candidates:
                return None
            return next((p for p in question_places if p in candidates), candidates[0])

        origin_group, destination_group = split_route(query, self._places.mention_spans(query))
        destination = pick(destination_group) or places[0]
        origin = pick(origin_group)
        return (origin if origin != destination else None), destination

    def _answer_places(self, prepared: Prepared, body: str) -> list[CampusPlace]:
        """Tarjetas de la respuesta (HU-44).

        Orden: el destino de la ruta, los lugares de la pregunta, los que nombra el texto del LLM
        (en orden de aparición) y el del mejor documento. Sin repetir y como mucho `MAX_PLACES`.
        Una mención ambigua cuenta solo si uno de sus lugares ya estaba por la pregunta o la
        búsqueda (RF-44.5). Solo se lee `body`: ni los mensajes fijos ni la invitación final
        (RF-44.7).
        """
        known = [*prepared.question_places, *([prepared.top_place] if prepared.top_place else [])]
        ordered: list[CampusPlace] = []
        # Ruta: primero el destino y luego el origen (HU-46).
        if prepared.draw_route and prepared.route_destination:
            ordered.append(prepared.route_destination)
            if prepared.route_origin:
                ordered.append(prepared.route_origin)
        ordered.extend(prepared.question_places)
        for candidates in self._places.mentions(body) if body else []:
            if len(candidates) == 1:
                ordered.append(candidates[0])
            else:
                ordered.extend(c for c in candidates if c in known)
        if prepared.top_place:
            ordered.append(prepared.top_place)

        unique: list[CampusPlace] = []
        for place in ordered:
            if place not in unique:
                unique.append(place)
        return unique[:MAX_PLACES]

    def _compose(
        self,
        body: str,
        places: list[CampusPlace],
        route: tuple[CampusPlace | None, CampusPlace] | None = None,
    ) -> str:
        """Une la respuesta del LLM con una invitación a ver el mapa o la ruta.

        Con `route` (origen, destino), la invitación nombra el botón «Cómo llegar» de la tarjeta del
        destino (RF-46.4): la ruta no se traza sola.
        """
        parts: list[str] = []
        if body:
            parts.append(body)
        elif places:
            first = places[0]
            parts.append(
                f"{first.name}. Horario: {first.schedule}." if first.schedule else f"{first.name}."
            )

        if route:
            origin, destination = route
            span = f"desde {origin.name} hasta {destination.name}" if origin else f"a {destination.name}"
            parts.append(f'Toca "Cómo llegar" para ver la ruta {span}.')
        elif places:
            nudge = (
                'Toca "Ver en mapa" para ubicarlo.'
                if len(places) == 1
                else 'Toca "Ver en mapa" en cualquiera para ubicarlo.'
            )
            parts.append(nudge)

        if len(parts) > 1 and _ends_with_list(parts[0]):
            # Tras una lista, la invitación va aparte para no quedar pegada al último punto.
            return parts[0].rstrip() + "\n\n" + " ".join(parts[1:])
        return " ".join(parts)


_LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s")


def _ends_with_list(text: str) -> bool:
    """Si la última línea del texto es un punto de una lista («- …», «* …», «1. …»)."""
    lines = text.rstrip().splitlines()
    return bool(lines) and bool(_LIST_ITEM.match(lines[-1]))


def build_engine(settings: Settings | None = None) -> RAGEngine:
    """Construye el motor según la configuración (mock o real).

    Las implementaciones concretas (retriever y LLM) las decide
    `app.rag.providers` a partir de la configuración. En modo real, si falta
    una llave o dependencia se lanza `RagProviderError` con un mensaje claro.
    """
    settings = settings or get_settings()
    return RAGEngine(
        retriever=build_retriever(settings),
        llm=build_llm_provider(settings),
        top_k=settings.rag_top_k,
        score_threshold=settings.rag_score_threshold,
        admit_threshold=settings.rag_admit_threshold,
        places=get_place_directory(),
    )


@lru_cache
def get_engine() -> RAGEngine:
    """Devuelve una instancia cacheada del motor RAG."""
    return build_engine()
