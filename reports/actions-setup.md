# Verificación de GitHub Actions — 1 de diciembre de 2026

## Actualización: selecciones experimentales y seguimiento funcionando

[Prueba final con selecciones](https://github.com/estebanfdogm/codex/actions/runs/46756611210): éxito; **71 tests aprobados**, documento nuevo enviado y recepción verificada en Telegram a las **17:09 de Colombia**. [Reporte completo](https://github.com/estebanfdogm/codex/actions/runs/46756611210#summary-143033793403).

Se registraron prospectivamente tres pronósticos para el 2 de diciembre: Liverpool contra Sunderland, Man City contra Leeds y Barcelona contra Ath Madrid. Son resultados 1X2 calculados por el modelo para comparar acierto/fallo, **no recomendaciones validadas para apostar**. El documento marca explícitamente que las cuotas publicadas de Liverpool y Barcelona no alcanzan su umbral matemático; incluso Man City mantiene bloqueada la elegibilidad por validación, lesiones y liquidez pendientes. Las cuotas son referencias del CSV, sin acceso a Betplay ni autenticación de Odds API.

La primera prueba registró los pronósticos a las 17:07, antes de los partidos. La segunda los recuperó de `sportsvalue-paper-study` con sus timestamps originales, sin duplicarlos ni sustituirlos retrospectivamente. El reporte programado de las 08:00 incorpora ese seguimiento, admite hasta tres pronósticos nuevos al día cuando hay datos suficientes y comprueba resultados de días anteriores. No registra tickets ni stakes, no calcula ROI sin cuotas ejecutables y no toca el bankroll ni el diario original. El modo manual `preview` permite una prueba adicional sin reemplazar el recibo de la entrega diaria.

La entrega y el seguimiento experimental sí funcionan. **Siguen pendientes ODDS_API_KEY, validación deportiva/contextual y migración del diario original para el modo completo `journal`**; no se declara que todo ese alcance esté terminado. Las secciones siguientes conservan los hitos anteriores.

## Actualización: reportes informativos diarios funcionando

A petición del usuario, se activó el modo `information` como ejecución diaria de `daily.yml` a las **08:00 America/Bogota**, desde el 2 de diciembre. Genera un documento nuevo con fecha/hora de Colombia, últimos resultados disponibles de Premier y LaLiga, fuentes y estado de los datos. Sin clave Odds API no publica cuotas ni agenda autenticada y mantiene «Hoy no apostar». No ofrece selecciones ni stakes sin validación.

- [Primera ejecución diaria de prueba](https://github.com/estebanfdogm/codex/actions/runs/46752545246): éxito; **67 tests aprobados**, Markdown nuevo generado y entregado a Telegram a las 16:46. [Reporte en el resumen del run](https://github.com/estebanfdogm/codex/actions/runs/46752545246#summary-143019298527). El documento también está en el artefacto `daily-reports`.
- [Segunda ejecución con otro runner](https://github.com/estebanfdogm/codex/actions/runs/46752731089): éxito; **67 tests aprobados**, recibos restaurados desde artefactos y entrega `already_sent`, sin duplicar el documento de hoy.
- Ambas ejecuciones confirmaron `journal_modified=false`. Este modo no abre ni crea el diario original, no reinicia su reloj paper ni cambia el bankroll. Los recibos informativos están separados de los artefactos del diario.

La migración del diario de Cloud y ODDS_API_KEY siguen pendientes para el modo completo `journal`, disponible únicamente por ejecución manual. **Esas tareas ya no impiden recibir información diaria para pruebas.** El programador local sigue desactivado. GitHub puede retrasar el horario programado. Las secciones siguientes conservan la evidencia de la configuración anterior a esta activación.

## Tests

[Run manual verificado](https://github.com/estebanfdogm/codex/actions/runs/46750683024): éxito; **64 tests pasan** en Ubuntu, Python 3.12. Incluye restauración de saldo/reloj y rechazo de crear otro diario cuando existe uno documentado. Un test heredaba GITHUB_RUN_ATTEMPT del runner en los reintentos; ya está aislado. Los tests anteriores en rojo no representan el estado final.

## Telegram

Bot creado: [@EstebanSportsvaluePaperBot](https://t.me/EstebanSportsvaluePaperBot). Se envió `/start` desde la sesión del usuario, se verificó `getMe`, un único destinatario privado con el usuario exacto y `getChat`. `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` se guardaron directamente en GitHub Secrets mediante su interfaz; el run confirmó que el ID configurado coincide. No se usó el teléfono como ID y no se eligió entre varios destinatarios.

Actions entregó `reporte.md` y su recepción se comprobó en Telegram a las 16:36 de Colombia. Es una copia identificada del [reporte publicado](https://github.com/estebanfdogm/codex/blob/Proyectos-de-estudios/reports/daily/2026-12-01.md), **no una nueva generación diaria**. Esta prueba no inicializó ni modificó el diario de producción.

## Programación

`daily.yml` conserva `0 13 * * *`: 08:00 America/Bogota. La rama por defecto es `Proyectos-de-estudios`. La variable de GitHub `BANKROLL_INITIAL_COP=100000` está guardada. El lanzador local y `daemon` requieren habilitación explícita y permanecen desactivados por defecto. No se encontraron procesos Python ni tareas programadas de Sportsvalue en este equipo. El chat anterior documenta que detuvo su scheduler de Cloud.

GitHub puede retrasar las ejecuciones programadas; no garantiza puntualidad exacta. El workflow conserva los artefactos de estado y falla si falta el diario requerido, sin restablecer saldo ni reloj.

## Cuotas

`ODDS_API_KEY` pendiente. El panel oficial de The Odds API presenta inicio de sesión; no había sesión autenticada ni recibo del proveedor en el correo conectado. El usuario debe iniciar sesión en https://dash.the-odds-api.com/ o guardar su clave directamente en GitHub Secrets. No se solicitó ni publicó la clave en chat. No se ha confirmado acceso autenticado a cuotas.

## Persistencia y ejecución diaria

El diario original está documentado en el chat «Configurar apuestasdeportivas», en Cloud: `/workspace/codex/data/journal/ledger.sqlite3`. No está incluido en Git ni disponible en las carpetas locales revisadas. El reporte existente documenta 100.000 COP paper, cero exposición y paper obligatorio hasta **2026-12-29T13:03:58.474243-05:00**.

Antes de ejecutar `Daily paper report`, recuperar una copia consistente del diario original y sus recibos (`data/runtime/run-*.json`, `telegram-*.json` si existen), validar integridad y migrarla a la persistencia de Actions. No reconstruir el historial desde un saldo ni crear otra fecha de inicio. Se añadió un bloqueo que reconoce el diario documentado y rechaza un bootstrap nuevo. Por esa razón no se inició un run diario de producción que inevitablemente fallaría sin el respaldo.

El diario original, su saldo y su reloj no se han reiniciado. La persistencia remota de producción y la nueva generación diaria siguen sin verificar hasta completar la migración. Se mantiene paper al menos 28 días, sin transición automática a dinero real. Deportes y combinadas siguen bloqueados; no hubo acceso a Betplay, scraping ni colocación de apuestas.
