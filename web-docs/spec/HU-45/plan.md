# HU-45 · Plan técnico

- **Spec:** [spec.md](spec.md)
- **Estado:** Aprobado

> `plan.md` dice **cómo** se construye lo que pide `spec.md`: diseño, archivos y decisiones. No repite los requisitos; los referencia por ID.

## 1. Enfoque
- **Admisión por búsqueda.** En `RAGEngine.prepare`, cuando la pregunta no pasa los guardrails léxicos ni nombra un lugar, se busca igual. Si el mejor fragmento válido (publicado) llega al umbral de admisión, la pregunta sigue con esos mismos fragmentos. Si no, se da la respuesta temprana de fuera de tema.
- **Umbral calibrado.** El umbral es un ajuste nuevo, `RAG_ADMIT_THRESHOLD`. Se fija con un conjunto de preguntas de ejemplo y un comando de calibración que usa los embeddings reales.

## 2. Datos y tipos
- **`Settings.rag_admit_threshold: float`**: valor provisional `0.70` hasta calibrar; después, el que dé la calibración.
  - El motor usa `max(admit, score_threshold)` (RF-45.4).
- **`backend/app/rag/scope_examples.json`:** `{ "in_scope": [str], "out_of_scope": [str] }`, unas 20 preguntas de cada lista.
  - Las del campus no tienen palabras del vocabulario: son las que ponen a prueba el paso nuevo.
  - Las de fuera tampoco pasan los guardrails léxicos; si los pasaran, la prueba no valdría.
- **Salida de la calibración** (en consola): el mejor puntaje de cada pregunta, el mínimo de las del campus, el máximo de las de fuera y el umbral sugerido. Si las dos listas se solapan, lo dice, junto con las preguntas del campus que quedarían fuera al priorizar no aceptar las de fuera (pregunta abierta 2).

## 3. Archivos
| Ruta | Qué hace | Cubre |
|---|---|---|
| `backend/app/config.py` | `rag_admit_threshold` | RF-45.4 |
| `backend/app/rag/engine.py` | `admit_threshold` en el constructor; admisión por búsqueda en `prepare` reutilizando los fragmentos | RF-45.1–45.3, 45.7–45.10 |
| `backend/app/rag/scope_examples.json` (nuevo) | Preguntas de ejemplo dentro y fuera del campus | RF-45.5, 45.6 |
| `backend/app/rag/calibrate_scope.py` (nuevo) | `python -m app.rag.calibrate_scope`: mejor puntaje por pregunta con el retriever configurado; resumen y umbral sugerido | RF-45.5 |
| `scripts/dev.sh` | Comando `calibrate-scope` (lo corres tú) | RF-45.5 |
| `backend/app/rag/llm.py` | `REWRITE_PROMPT` con reglas en lista, ejemplos y la marca `FUERA_DE_TEMA` (`OFF_TOPIC_MARKER`) | RF-45.11 |
| `backend/app/rag/followup.py` | `_valid_rewrite` reconoce la marca y `resolve_question` devuelve `OFF_TOPIC` | RF-45.11 |
| `backend/app/rag/engine.py` (`prepare`, `_compose`) | Con `OFF_TOPIC`, respuesta temprana `out_of_scope` sin búsqueda; invitación tras `\n\n` si el texto acaba en lista | RF-45.11, 45.12 |
| READMEs del backend | Admisión por búsqueda, ajuste y calibración | — |

## 4. Detalle
- **`prepare`**, con las líneas nuevas en el lugar del rechazo de hoy:
  ```
  verdict = guardrails.check(query)
  lexical = verdict.allowed or places.find(query)
  chunks = retriever.retrieve(query, top_k)          # antes solo si `lexical`
  valid = [c for c in chunks if publicado(c)]
  if not lexical and not any(c.score >= admit for c in valid):
      return early(out_of_scope)
  relevant = [c for c in valid if c.score >= score_threshold]
  ```
  El resto no cambia: lugares, «sin información», ruta y HU-44. Para las preguntas con palabras del campus el orden de las llamadas es el de hoy (RF-45.1, 45.8). Para las demás, la búsqueda se hace una sola vez y la respuesta la reutiliza (RF-45.9).
- **`calibrate_scope`:**
  1. Construye el retriever con `build_retriever(settings)`, igual que el motor.
  2. Para cada pregunta toma el mejor puntaje, sin filtrar por umbral, e imprime una tabla.
  3. Sugiere `(máximo de las de fuera + mínimo de las del campus) / 2` cuando separan. Si se solapan, sugiere el máximo de las de fuera más 0,01, que prioriza no aceptar lo de fuera, y lista las del campus que quedarían rechazadas.
  4. Sale con código 0 si separa y 1 si no.
  - No escribe nada en la base.
- **Al calibrar:** se fija el valor en `config.py` (y en `.env.example` si aparece) y se anota el resultado en el historial de este plan.

## 5. Decisiones
| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Umbral de admisión aparte del de relevancia | Reusar 0,55 | Con los embeddings de Gemini las similitudes salen altas y juntas; el umbral para responder es demasiado laxo para decidir el tema (pregunta abierta 1) |
| Admitir según el mejor fragmento publicado | Promedio de los k mejores | Basta con un fragmento claramente parecido para que la pregunta sea del campus; el promedio castiga temas con un solo documento |
| Calibración como comando que corres tú, no como test | Test de integración con Gemini | Gasta cuota y depende de la red; los tests usan un retriever falso con puntajes fijos |
| Ejemplos en un JSON del backend | En los tests | El comando los lee; un test comprueba que siguen siendo válidos (ninguno pasa los guardrails léxicos) |

## 6. Estrategia de pruebas
| Requisito | Test |
|---|---|
| RF-45.1 | `test_engine.py` › con palabras del campus se responde igual aunque el mejor fragmento esté bajo el umbral de admisión |
| RF-45.2, 45.9 | `test_engine.py` › sin palabras del campus y un fragmento sobre el umbral: se responde y el retriever se llamó una sola vez |
| RF-45.3 | `test_engine.py` › sin palabras y bajo el umbral → `out_of_scope` |
| RF-45.4 | `test_engine.py` › un umbral de admisión menor que el de relevancia se eleva |
| RF-45.6 | `test_scope_examples.py` › ninguna pregunta de fuera pasa los guardrails léxicos; con un retriever falso de puntajes bajos, todas dan `out_of_scope` |
| RF-45.5 | `test_scope_examples.py` › el JSON es válido (≥ 15 por lista, sin repetidos); `test_calibrate_scope.py` › umbral sugerido y código de salida con un retriever falso |
| RF-45.7 | `test_engine.py` › una pregunta admitida sin fragmentos sobre el umbral de relevancia → `no_info` |
| RF-45.10 | `test_engine.py` con el motor mock › «¿dónde puedo almorzar?» se admite por búsqueda (bolsa de palabras) |
| RF-45.11 | `test_followup.py` › la marca (con mayúsculas, puntos o negritas) da `OFF_TOPIC`; el prompt tiene la marca y ejemplos. `test_engine.py` › con conversación y la marca: `out_of_scope`, sin lugares y sin búsqueda; sin la marca, la reescritura sigue igual |
| RF-45.12 | `test_engine.py` › `_compose` separa la invitación tras una lista (también la de la ruta) y no en un texto normal |

**A mano:** correr `./scripts/dev.sh calibrate-scope`, fijar el umbral y probar los escenarios 1 a 4 con Gemini real.

## 7. Riesgos
- **Solapamiento:** si las listas no se separan, algunas preguntas del campus seguirán rechazándose (pregunta abierta 2). El panel las mostrará en «Preguntas sin respuesta».
- **Costo:** las preguntas sin palabras del campus ahora gastan un embedding. Mientras no exista el límite de peticiones (`../../mejoras-asistente.md`, punto 3), alguien podría gastar cuota de embeddings con preguntas ajenas.
- **El umbral depende del modelo de embeddings:** si se cambia el modelo o la dimensión, hay que volver a calibrar. Queda anotado en el README.

## 8. Historial
- 2026-11-30 · Plan creado.
- 2026-11-30 · T1 a T5 hechos. Valor provisional `RAG_ADMIT_THRESHOLD=0.70` (también en `.env.example`) hasta calibrar (T6).
- 2026-11-30 · Calibración con gemini-embedding-001 (768d), 22 + 22 preguntas:
  - Del campus: de 0,584 («¿Hay cajero automático?») a 0,702 («¿Hay transporte interno?»).
  - Ajenas: de 0,501 a 0,599 («Recomiéndame un restaurante en Barranco»).
  - Las listas se solapan. Según la pregunta abierta 2, se fija `RAG_ADMIT_THRESHOLD=0.61`: ninguna ajena admitida y 16 de 22 del campus admitidas.
  - Quedan fuera cajero, imprimir, teatro, cargar el celular, estacionar y sacar dinero; se vigilan en el panel.
  - El margen sobre la ajena más alta es de 0,011, así que alguna pregunta ajena real puede colarse. En ese caso el LLM solo tiene contexto del campus y responde que no tiene esa información.
  - Además, `calibrate_scope` cierra el pool de la base al terminar: antes Python mostraba un aviso al salir.
- 2026-11-30 · RF-45.11 y 45.12 tras la prueba manual. La regla de respaldo de HU-42 (sin LLM) sigue heredando el lugar en preguntas cortas; solo ocurre si la reescritura falla.
