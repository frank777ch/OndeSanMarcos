# HU-44 · Plan técnico

- **Spec:** [spec.md](spec.md)
- **Estado:** Ejecutado

> `plan.md` dice **cómo** se construye lo que pide `spec.md`: diseño, archivos y decisiones. No repite los requisitos; los referencia por ID.

## 1. Enfoque
Todo ocurre en el backend, en `RAGEngine.finish`. Es el único punto por el que pasa el texto del LLM, tanto en la respuesta completa como en la respuesta por partes (HU-43).

1. Un método nuevo del directorio, `mentions(text)`, devuelve las menciones del texto en orden. Cada mención lleva sus lugares candidatos y ya trae resueltos los solapamientos.
2. `finish` combina, en este orden:
   - los lugares de la pregunta;
   - las menciones de la respuesta, con las ambiguas resueltas o descartadas;
   - el lugar del mejor fragmento.

   Quita duplicados y se queda con 6.

La web no cambia: ya muestra todas las tarjetas que llegan.

## 2. Datos y tipos
- **`PlaceDirectory.mentions(text) -> list[list[CampusPlace]]`**: una entrada por mención, en orden de aparición, con los lugares que comparten esa palabra clave. Más de un lugar significa que la mención es ambigua.
- **`Prepared`** gana `question_places: list[CampusPlace]` y `top_place: CampusPlace | None`. Son las dos señales que hoy junta `_detect_places`.
  - `places` sigue siendo su unión, y se usa como hoy para decidir «sin información» y la ruta.
- **`MAX_PLACES = 6`** en `engine.py`.

## 3. Archivos
| Ruta | Qué hace | Cubre |
|---|---|---|
| `backend/app/places/directory.py` | `mentions(text)`: todas las apariciones de palabras clave (palabra completa, texto normalizado); de las que se solapan se queda con la más larga; agrupa los lugares que comparten esa palabra | RF-44.1, 44.4, 44.6 |
| `backend/app/rag/engine.py` | `Prepared` con `question_places` y `top_place`; `finish` combina, resuelve ambiguas, quita duplicados y limita a 6; la ruta sigue yendo al primero de `prepared.places` | RF-44.2–44.5, 44.7–44.9, 44.11 |
| READMEs del backend | Cómo se eligen las tarjetas | — |

## 4. Detalle
- **`mentions(text)`:**
  1. Normaliza el texto: minúsculas y sin tildes, como `find`.
  2. Busca cada palabra clave de cada lugar con `finditer` y el mismo límite de palabra que `_matches`. El resultado son tramos `(inicio, fin, palabra, lugar)`.
  3. Ordena por largo descendente y, a igual largo, por inicio. Toma un tramo solo si no se solapa con otro ya tomado (RF-44.4).
  4. Agrupa por `(inicio, fin)` los lugares que comparten la misma palabra en ese tramo.
  5. Devuelve los grupos ordenados por inicio.
- **`finish(prepared, body)`:**
  - **Orden:**
    1. `prepared.places[0]`, si hay ruta, para que la ruta y la primera tarjeta coincidan (RF-44.2);
    2. `question_places`;
    3. cada mención de `mentions(body)`:
       - un candidato → ese;
       - varios → el que ya esté en `question_places` o sea `top_place`, si lo hay; si no, nada (RF-44.5);
    4. `top_place`.
  - Sin duplicados, y como mucho `MAX_PLACES`.
  - Solo se busca en `body`, el texto del LLM. Los mensajes fijos («fuera de tema», «sin información») nunca pasan por `finish`, y la invitación final la añade `_compose` después (RF-44.7).
  - `_compose` recibe la lista final para el singular o plural (RF-44.9) y el destino de la ruta por separado: `prepared.places[0]`, como hoy.
- **Registro (RF-44.10):** `api/chat.py` ya registra todos los `locations` de la respuesta, así que no cambia.

## 5. Decisiones
| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Buscar en `finish`, sobre el texto del LLM | Buscar en el texto final que ve el visitante | El final incluye la invitación y podría incluir mensajes fijos (RF-44.7) |
| Tramo más largo sin solaparse | `find(text)`, que ordena por largo pero devuelve todos | `find` daría la cafetería y también la facultad para «Cafetería de la Facultad de Ingeniería Civil» (escenario 3) |
| La ruta y su tarjeta van primero | Respetar el orden de RF-44.2 aunque la ruta vaya a otro lugar | Si la pregunta no nombra un lugar (por ejemplo «¿cómo llego?» con el lugar heredado por la búsqueda), la tarjeta del destino debe ser la primera, como hoy |
| Web sin cambios | Componente para muchas tarjetas | `AssistantMessage` ya lista todas; 6 caben bien |

## 6. Estrategia de pruebas
| Requisito | Test |
|---|---|
| RF-44.1, 44.4 | `test_place_directory.py` › `mentions`: orden, palabra completa, el tramo más largo gana |
| RF-44.5 | `test_place_directory.py` › una sigla compartida da varios candidatos; `test_engine.py` › sin pista no añade, con la pregunta sí |
| RF-44.1, 44.2, 44.9 | `test_engine.py` con un LLM falso › escenarios 1 y 2 |
| RF-44.3 | `test_engine.py` › lugar nombrado dos veces y también en la pregunta → una tarjeta |
| RF-44.6 | `test_engine.py` › un lugar no publicado en el texto no da tarjeta |
| RF-44.7 | `test_engine.py` › sin información y fuera de tema sin tarjetas; la invitación no cuenta |
| RF-44.8 | `test_engine.py` › 8 lugares → 6 |
| RF-44.10, 44.11 | `test_chat_stream.py` › `done` trae todos y el registro guarda todos |

**A mano:** con Gemini real, preguntas como «¿dónde puedo almorzar en el campus?» o «¿qué bibliotecas hay?».

## 7. Riesgos
- **Palabras clave genéricas:** una palabra clave muy común («civil», «economía») puede dar tarjetas en respuestas que la usan con otro sentido. Las compartidas se descartan si son ambiguas (RF-44.5); las únicas no. Si aparece un caso así, se arregla quitando esa palabra clave del lugar en el panel de administración.
- **Rendimiento:** el directorio tiene unos 50 lugares con unas pocas palabras clave cada uno, y la búsqueda es lineal sobre un texto corto. Es despreciable frente al LLM.

## 8. Historial
- 2026-11-30 · Plan creado.
- 2026-11-30 · Ejecutado sin cambios respecto al plan.
