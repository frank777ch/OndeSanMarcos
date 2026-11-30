# HU-06 · Tareas

- **Spec:** [spec.md](spec.md) · **Plan:** [plan.md](plan.md)

> En el orden en que se ejecutan. Cada tarea apunta a los requisitos que cubre; se marca `[x]` al terminar.

## Tareas
- [x] T1 · `suggestions.ts` con las 9 preguntas y `pickSuggestions`; tests (RF-06.5)
- [x] T2 · `SuggestedQuestions`: grilla de 3 columnas, envío al tocar, deshabilitado al enviar, accesible; tests (RF-06.1–06.3, 06.6–06.8)
- [x] T3 · `ChatInput` la muestra encima de la caja solo con el chat vacío; tests (RF-06.1, 06.4)
- [x] T4 · README de la web, si describe el chat

### Prueba manual (la haces tú)
- [x] T5 · Escenarios 1 a 5: 360 px y escritorio, tema claro y oscuro, teclado

## Verificación final
- [x] Web: 755 pruebas en verde; `lint`, `vite build` y `tsc -b` sin errores nuevos
- [x] Escenarios de `spec.md` comprobados (1, 2, 5 con tests; 1 a 5 a mano en móvil y escritorio)
- [x] `spec.md` en «Implementada»; tabla resumen y título en `../../histories.md` con ✅; estado en `../../mejoras-asistente.md`
- [x] Commit `feat(web): HU-06 …` con spec, plan, task y código

## Pendiente / notas
- Mejora futura: sugerencias a partir de las preguntas frecuentes del panel (HU-41).
