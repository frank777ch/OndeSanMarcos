-- V15 · Pregunta entendida de las consultas al asistente (HU-42).
--
-- Con la conversación abierta, «¿y a qué hora abre?» se entiende como una pregunta sobre el lugar
-- del que se hablaba. Esa pregunta se guarda aquí (enmascarada, como `query`) cuando es distinta de
-- la original, para que el panel de estadísticas muestre de qué trataba. Se purga con `query`
-- a los 90 días. Las filas anteriores quedan en null.
alter table chat_logs add column understood_query text;
