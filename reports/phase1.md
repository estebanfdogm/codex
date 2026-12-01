# Fase 1 — evaluación histórica

Ninguna apuesta está garantizada. **Hoy no apostar.**

No hay deportes habilitados. Estos resultados son investigación, no recomendaciones.

Modelo y mezcla fijados antes de ejecutar: Poisson + Elo; peso propio 50 %, reducido a 25 % si la diferencia supera 15 puntos porcentuales. Pinnacle pesa 3; otras casas 1.

Entrenamiento: 2022/23. Validación temporal: 2023/24. Prueba: 2024/25. No se ajustan parámetros usando estos resultados. Actualización expansiva solo con días anteriores; mínimo 200 partidos previos en la liga y 5 por equipo.

| Liga / período | N | Log-loss propio / mercado / mezcla | Brier mezcla | ECE mezcla | Apuestas referencia | ROI referencia |
|---|---:|---|---:|---:|---:|---:|
| E0 / validación | 365 | 0.9520 / 0.9191 / 0.9253 | 0.5450 | 0.0399 | 82 | -22.9% |
| E0 / prueba | 284 | 1.0157 / 0.9764 / 0.9854 | 0.5887 | 0.0331 | 52 | 1.6% |
| SP1 / validación | 365 | 0.9579 / 0.9540 / 0.9521 | 0.5663 | 0.0283 | 59 | -20.2% |
| SP1 / prueba | 274 | 0.9893 / 0.9677 / 0.9740 | 0.5781 | 0.0143 | 51 | 1.6% |

## Interpretación y límites

- Brier multiclase: suma sobre los tres resultados (rango 0–2). ECE: 10 intervalos sobre todas las probabilidades de clase; las tablas completas están en results.json.
- ROI a stake fijo de una unidad, máximo una selección por partido, edge > 5 %, cuotas 1.50–3.50; no incluye gestión de bankroll, límites diarios, impuestos, comisiones ni restricciones de ejecución.
- Oferta simulada: B365; referencia: Pinnacle, William Hill y Bwin sin margen. No representa Betplay. Solo mercados 1X2 completos con Pinnacle y al menos otra casa.
- Se usan columnas iniciales de cuotas, nunca las columnas de cierre. El proveedor no certifica aquí el instante de captura: no es posible demostrar que las cuotas fueran ejecutables al decidir. Los resultados solo se incorporan en días posteriores.
- No hay información verificada de lesiones, liquidez ni horarios de decisión. No se certifica ausencia de fuga temporal en las cuotas. El modelo no usa forma ni estadísticas posteriores del partido.
- No se declara un deporte rentable por un ROI positivo aislado. Hace falta confirmar con cuotas ejecutables y datos fechados fuera de muestra; no se generan apuestas en esta fase.

## Cobertura pendiente

| Deporte / competición | Estado |
|---|---|
| Premier / LaLiga | Backtest exploratorio ejecutado, no habilitado |
| Liga BetPlay / Libertadores / Sudamericana / Champions | Sin histórico normalizado suficiente: descartado provisionalmente |
| NBA / MLB / ATP-WTA | Motor Elo contextual disponible; sin datos ni validación empírica: no habilitado |
| MMA/UFC | Motor Elo base; sin datos ni validación empírica: no habilitado |

The Odds API es un adaptador opcional de cuotas actuales. Su histórico puede requerir pago; una clave gratuita no garantiza Pinnacle ni cobertura de todas las ligas. Todavía no integra lesiones o resultados de otros deportes.

Las fases 2 (valor/bankroll), 3 (reporte diario) y 4 (automatización a las 08:00 America/Bogota) quedan pendientes de revisión de esta entrega.
