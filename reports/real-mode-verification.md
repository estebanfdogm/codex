# Verificación del modo real — 1 de diciembre de 2026, Colombia

Este documento describe el estado actual y sustituye las conclusiones operativas de `actions-setup.md`, conservado como historial.

## Comprobado en GitHub Actions

- Rama por defecto: `Proyectos-de-estudios`; workflow **Sportsvalue bot** activo. Modo real por defecto, programador local desactivado, zona America/Bogota.
- [Última verificación](https://github.com/estebanfdogm/codex/actions/runs/46804689029): éxito sobre `b991a9ddb7da044672ed2a2308df0c187cd7fca7`, **86 tests aprobados** en Ubuntu/Python 3.12. Escaneo de patrones y valores secretos configurados en 260 objetos Git: ninguna coincidencia. Esto describe el alcance del escaneo, no una auditoría exhaustiva de cualquier credencial desconocida.
- [Ejecución manual diaria](https://github.com/estebanfdogm/codex/actions/runs/46802876631): éxito; Markdown generado, publicado en el resumen y artefacto daily-reports, y enviado a Telegram. Mensaje: `Hoy no hay apuestas con valor`. [Reporte del run](https://github.com/estebanfdogm/codex/actions/runs/46802876631#summary-143193511138).
- [Registro del bankroll y comando real /resumen](https://github.com/estebanfdogm/codex/actions/runs/46803723682): saldo real de **50.000 COP** confirmado por Telegram. El movimiento tiene origen auditado `user_authorized_initial_config`; no proviene del bankroll ficticio anterior.
- Persistencia comprobada en [rama data](https://github.com/estebanfdogm/codex/tree/data/tracking): JSON canónico, CSV y SQLite derivados, commits antes de confirmar mensajes y rechazo de conflictos sin force push. Las ejecuciones posteriores conservan un único movimiento real inicial, 11 predicciones y cero apuestas declaradas; no repiten las entregas confirmadas.
- Comandos implementados: `/tomada ID cuota stake`, `/omitida ID`, `/resultado ID gano|perdio|nula`, `/bankroll monto`, `/resumen`, `/pendientes`. Solo procesa al destinatario privado configurado.
- Liquidación 1X2, estadísticas, resumen semanal, recalibración, desactivación por muestras suficientes, caché, límites, reintentos, alertas de fallo y snapshots previos al inicio cubiertos por tests. Su cobertura automatizada no equivale a disponer ya de apuestas reales liquidadas o una muestra calibrada.

## Prueba integral aislada

[Artefacto verification](https://github.com/estebanfdogm/codex/actions/runs/46804689029/artifacts/15567914417) contiene `e2e-check.json`. El test recorre datos, modelo, valor, reporte, Telegram simulado, registro, snapshot de cierre, liquidación y exportación CSV/SQLite. Usa fuentes y transporte simulados en un estado independiente: una apuesta de 1.000 COP a cuota 2 gana, el saldo simulado pasa de 100.000 a 101.000 COP; repetir no duplica envío ni liquidación. **No creó apuestas en producción ni modificó los 50.000 COP reales.**

En producción sí se verificaron el reporte vacío, su entrega, getUpdates, `/resumen`, la confirmación del bankroll y la persistencia entre runners. La consulta de cuotas autenticadas también quedó verificada en el run posterior documentado abajo. La cadena completa con una apuesta realmente tomada sigue sin evidencia operativa.

## Horarios y permisos

`0 13 * * *`: reporte diario a las 08:00 Colombia. `0 */3 * * *`: comandos y liquidación. `*/15 * * * *`: comandos y consultas de cuotas solo dentro de la ventana previa al partido; sin candidatos no consume consultas de cuotas. Recuperación diaria en una ejecución automática posterior a las 08:00 si falta el reporte.

Permisos: `contents: write`, `actions: read`; concurrencia compartida con `cancel-in-progress: false`. Los commits de datos no disparan bucles. GitHub puede retrasar, agrupar o descartar ejecuciones programadas: no garantiza las 08:00 exactas ni el último precio antes del inicio. El CLV usa la última observación válida previa al comienzo y queda N/D cuando falta.

## Pendientes y pasos del usuario

1. **Clave de cuotas configurada y verificada**: se recuperó la clave existente de la sesión autorizada de The Odds API y se guardó directamente como `ODDS_API_KEY` en GitHub Secrets. [Run manual con cuotas autenticadas](https://github.com/estebanfdogm/codex/actions/runs/46808777967): éxito, **87 tests aprobados**, escaneo de 286 objetos Git sin coincidencias. A las 23:17 Colombia, el proveedor devolvió 19 eventos de Premier League y 22 de LaLiga; estado de ambos feeds `ok`, 4 créditos consumidos y 496 restantes. La respuesta pública queda en caché sin la credencial. El bankroll sigue en 50.000 COP con un único movimiento y cero apuestas. No se requiere intervención del usuario para este secreto.
2. **Validación insuficiente**: la calibración tiene cero resultados resueltos y la elegibilidad histórica sigue desactivada. Se necesitan datos prospectivos liquidados suficientes (mínimo configurado: 100) y evidencia histórica elegible antes de emitir selecciones. Añadir la clave o cambiar MODE no cumple esas condiciones.
3. **Apuestas efectivamente realizadas**: cuando exista una selección y el usuario la tome, enviar `/tomada ID cuota stake`; si el proveedor no permite verificar su resultado, responder `/resultado ID gano`, `perdio` o `nula`. Las cuotas ejecutadas y decisiones del usuario no se pueden inferir de sus recomendaciones.
4. **Diario paper anterior**: el archivo original de Cloud `/workspace/codex/data/journal/ledger.sqlite3` no está disponible en este checkout. Se conservaron las referencias, artefactos e historial; no se reinició su saldo ni su reloj. Para unificar ese diario se necesita una copia consistente del archivo original y sus recibos. La cuenta real nueva permanece separada.

No se accedió a Betplay ni se colocaron apuestas.

La actualización diaria consulta las ligas configuradas aunque no haya candidatos para hoy; los monitores mantienen la ventana previa al partido. La autenticación utiliza el encabezado x-api-key admitido por la [documentación oficial](https://the-odds-api.com/liveapi/guides/v4/#authentication), sin claves en URLs ni en el estado versionado. El reporte vacío de hoy ya tenía recibo de entrega y no se volvió a enviar.

## Actualización: validación histórica ejecutada

[Run final](https://github.com/estebanfdogm/codex/actions/runs/46811096585): 98 tests aprobados, 40 CSV de 2017/18 a 2024/25, 14.359 partidos y resumen enviado por Telegram (message_id 17). La rama data conserva la caché sin cambios entre runs. [Informe completo](backtest.md). Ninguna liga/mercado pasa los criterios: Premier 121 apuestas, ROI −14,78%, CLV −6,44%; las otras ligas no generan apuestas con los pesos seleccionados en desarrollo y las reglas de ejecución. Los resultados históricos ya pueden reemplazar el requisito de muestra prospectiva si una liga pasa; esta ejecución no habilitó ninguna. El bankroll real conserva un único movimiento de 50.000 COP y cero apuestas declaradas.

Integración final posterior: [run diario](https://github.com/estebanfdogm/codex/actions/runs/46811751093) con 99 tests aprobados, lector de fechas históricas corregido y 492 requests restantes. Sin incidencias de fuentes; histórico no elegible aplicado, bankroll e historial conservados.
