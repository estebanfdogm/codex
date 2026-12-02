# Sportsvalue

Bot de análisis, recomendaciones condicionales y registro de apuestas introducidas por el usuario. GitHub Actions ejecuta el análisis y procesa Telegram; no accede a Betplay ni coloca apuestas.

## Modo y configuración

`config.yaml` usa `mode: real` por defecto. La variable de entorno o de GitHub Actions `MODE=real|paper` tiene prioridad sobre el archivo. Las cuentas real y paper tienen movimientos separados. El usuario eligió **50.000 COP reales iniciales**: `initial_bankroll_cop: 50000` los registra una sola vez si aún no hay movimientos en la cuenta real. Una ejecución posterior o cambiar ese campo no reinicia una cuenta existente; los ajustes siguientes se hacen con `/bankroll monto` y quedan auditados. El saldo ficticio anterior no se convierte en dinero real.

Editar `config.yaml` en la rama por defecto `Proyectos-de-estudios`:

- `edge_min`: edge estrictamente superior al valor configurado; predeterminado 0.05.
- `kelly_fraction`: 0.25; `max_bet_fraction`: 0.02; `max_daily_fraction`: 0.05.
- `max_daily_bets`: 5; rango de cuotas `odds_min` 1.50 a `odds_max` 3.50.
- `min_calibration_samples`: 100 resultados prospectivos anteriores al día de decisión.
- `require_historical_validation`: true; una liga puede cumplir la validación histórica versionada en la rama `data` sin esperar 100 resultados prospectivos. Deben coincidir modelo, reglas y período inicial de entrenamiento. El registro anterior `reports/results.json` se conserva para el flujo previo.
- `min_disable_samples`: 100 apuestas liquidadas; `min_clv_samples`: 50 cierres observados. Un deporte, liga o mercado queda desactivado si ROI y CLV son negativos con ambas muestras suficientes.
- `closing_bookmaker`: pinnacle; `closing_window_minutes`: 20; `max_quote_age_minutes`: 15.
- `api_daily_budget`: 12 unidades indicadas por el proveedor; `api_reserve`: 30 créditos.
- TTL de cachés y máximo de intentos HTTP también son configurables.

Con 50.000 COP, `min_bet_cop: 500`, `max_bet_cop: 1000` y `stake_step_cop: 100` controlan el stake. Los 500 COP son un parámetro editable, no un mínimo de Betplay verificado. Si Kelly es menor que el mínimo, se eleva solo si caben el tope de 2%, el máximo absoluto y los presupuestos restantes; si no cabe, se descarta. `max_daily_loss_fraction: 0.05` y `max_weekly_loss_fraction: 0.10` equivalen inicialmente a 2.500 y 5.000 COP. Se descuentan pérdidas realizadas y exposición pendiente; los ajustes de saldo y las apuestas declaradas se conservan.

## Backtest histórico

Actions → **Historical validation** → Run workflow. Se descarga una vez y se conserva en `data:research/football-data/` cada CSV de las cinco ligas, temporadas 2017/18–2024/25, con manifiesto SHA-256. El bot reutiliza esas temporadas completas para entrenar. Los ensayos simulados se guardan en `research/simulated-bets.csv`, separados de `tracking/bets.csv`.

Se entrena con resultados anteriores al día, predice todos los partidos y después incorpora los resultados. Desarrollo: 2018/19–2020/21; holdout final: 2021/22–2024/25. Los pesos propios `[0.5, 0.25, 0.1, 0.0]` se comparan solo en desarrollo. Si ninguno pasa el filtro, se usa el de menor log-loss de desarrollo, se congela y se evalúa una sola vez en el holdout. No se optimiza contra ese resultado final.

`backtest_min_bets: 300`, mínimo 30 semanas, ROI y CLV positivos con ambos límites inferiores positivos. Bootstrap semanal de 3.000 réplicas, corrección Bonferroni para ROI y CLV en las cinco ligas. Solo se habilita 1X2 en ligas que pasan; no se habilitan combinadas. El CLV histórico usa probabilidad no-vig del cierre Pinnacle. Se publican calibración, Brier y log-loss para todos los partidos predecibles. [Reporte completo](reports/backtest.md).

Las cuotas PS/B365 son previas al cierre según el archivo, sin timestamp individual: no se identifican como primera apertura exacta ni como ejecuciones de Betplay. PSC se usa exclusivamente para evaluar después. El período termina antes de la incidencia de Pinnacle desde julio de 2025 documentada por Football Data.

El workflow guarda la validación y el resumen Markdown en `data:research/`, publica el artefacto `historical-backtest`, muestra el informe en su resumen y envía un resumen corto por Telegram. El archivo `reports/backtest.md` del código es la copia publicada de la última verificación revisada; cada nueva ejecución conserva su informe vigente en la rama data y el artefacto.

`api_monthly_budget: 500`, `api_daily_budget: 12`, `api_reserve: 30` y `api_max_leagues_per_execution: 2` limitan las cuotas en vivo. Solo mercado `h2h`, dos regiones, respuestas cacheadas y presupuesto repartido entre los días restantes del mes; la consulta diaria rota ligas si hay más de dos habilitadas. Los monitores consultan solo la ventana previa al inicio. El reporte incluye los requests restantes informados por el proveedor. Descargar CSV históricos no consume créditos de The Odds API.

Los límites se aplican a las recomendaciones. `/tomada` registra lo que el usuario declara haber hecho, sin modificarlo para que coincida con los topes del modelo. No se reinicia el historial al ajustar el saldo.

## Reporte

Cuando hay selecciones que cumplen los controles: ID, partido, fecha/hora Colombia, mercado, selección, cuota mínima aceptable en Betplay, stake en COP, probabilidad, edge al mínimo y confianza. Si una fuente secundaria falta, se añade una línea de fuentes al reporte con selecciones.

Si no hay selecciones, el mensaje empieza con:

```
Hoy no hay apuestas con valor
```

Se añade una línea si ninguna liga supera el filtro histórico y otra con los requests restantes cuando están disponibles. No se envían avisos ni textos de advertencia en el reporte. No se inventan cuotas de Betplay: el precio mínimo es condicional y el usuario registra su cuota real con `/tomada`.

## Secretos y variables

En Settings → Secrets and variables → Actions:

| Nombre | Tipo | Uso |
|---|---|---|
| TELEGRAM_BOT_TOKEN | Secreto | Token del bot creado con BotFather |
| TELEGRAM_CHAT_ID | Secreto | Chat privado verificado con /start; no es el teléfono |
| ODDS_API_KEY | Secreto | Cuotas actuales y scores compatibles |
| MODE | Variable opcional | real o paper; sin ella se usa config.yaml |

`GITHUB_TOKEN` lo proporciona Actions; el workflow requiere `contents: write` para la rama `data` y `actions: read` para importar el seguimiento previo. No crear un PAT. Secretos solo en GitHub Secrets o `.env` local ignorado; no se solicitan en chat.

El escáner revisa los objetos Git disponibles, patrones de claves y valores exactos de los secretos configurados sin imprimir coincidencias. Si encuentra una clave, detiene la ejecución. No sustituye una auditoría de credenciales desconocidas u objetos fuera del repositorio accesible.

## Comandos de Telegram

| Comando | Resultado |
|---|---|
| `/tomada ID cuota stake` | Registra la apuesta confirmada por el usuario. Ejemplo de formato: `/tomada ABC1234567 2.10 1000` |
| `/omitida ID` | Marca la selección omitida en el modo activo |
| `/resultado ID gano` | Registra ganada |
| `/resultado ID perdio` | Registra perdida |
| `/resultado ID nula` | Anula sin beneficio ni pérdida |
| `/bankroll monto` | Ajusta el saldo mediante un movimiento auditado; no borra apuestas |
| `/resumen` | Saldo, P/L, ROI, yield, drawdown, racha, CLV y desglose por deporte/liga/mercado |
| `/pendientes` | Apuestas tomadas aún sin resultado |
| `/help` | Formatos admitidos |

Importes sin separadores de miles: `100000`, no `100.000`. Los IDs aparecen en los reportes y se conservan aunque se reejecute el análisis. Solo se admiten mensajes privados cuyo chat y remitente coinciden con TELEGRAM_CHAT_ID. Otros chats no modifican el registro ni reciben respuestas.

`getUpdates` se consulta al principio de cada ejecución. El offset, las apuestas y las confirmaciones se guardan antes del envío. Un update repetido no vuelve a crear una apuesta ni a aplicar un movimiento. Una liquidación repetida idéntica no paga dos veces; un resultado conflictivo no se sobrescribe.

## Persistencia y conflictos

La rama `data` contiene:

- `tracking/tracking.json`: estado auditable canónico, offset, movimientos, predicciones, cotizaciones observadas, cachés y bandeja de salida.
- `tracking/bets.csv`: exportación de apuestas con stakes, resultados y CLV.
- `tracking/tracking.sqlite3`: tablas bets, predictions, outbox y metadata.

Los commits son fast-forward. Ante un cambio concurrente o rechazo de escritura no se fuerza el push ni se envían confirmaciones de operaciones no persistidas. La siguiente ejecución vuelve a cargar la rama remota y procesa los updates pendientes. `concurrency` serializa los jobs del bot.

Antes de cada envío se guarda su reserva; después se guarda su confirmación. Un timeout de envío puede dejar un resultado incierto: ese mensaje no se repite automáticamente. Un error inequívoco permite reintento. Revisar `tracking.outbox` para un envío pendiente de revisión; `/resumen` consulta el registro aun si se perdió una confirmación. No hay garantía de entrega exactamente una vez ante un corte entre la recepción de Telegram y la confirmación Git.

El diario SQLite original de Cloud y los artefactos anteriores no se eliminan ni se reinicializan. Los pronósticos prospectivos ya existentes se importan una vez desde `sportsvalue-paper-study`. El diario antiguo de `/workspace/codex/data/journal/` aún necesita una copia original para migrar su contabilidad; la nueva cuenta real no reconstruye ese historial a partir de un saldo.

## Resultados, CLV y estadísticas

Se comprueban resultados completos 1X2 de Premier/LaLiga de días anteriores con Football Data. Si faltan y existe un ID API, se intenta Scores API. Un resultado no verificable permanece pendiente y se solicita una vez con el comando exacto para completarlo. No se infieren anulaciones ni resultados de mercados no soportados.

ROI y yield se definen aquí como beneficio neto / importe liquidado no anulado. CLV = cuota tomada / última cuota observada antes del inicio − 1, indicando casa y timestamp; solo se calcula si la apuesta se registró antes de esa observación. Si no se capturó una cuota, es N/D. No se sustituye por una cuota posterior al partido. Se conserva la última observación dentro de la ventana previa; no se certifica que sea el cierre exacto de la casa.

La recalibración usa predicciones registradas antes de jugarse, resultados de días anteriores, ajuste de temperatura y un tramo temporal de comprobación. No se recalibra con resultados del propio día ni se utiliza una cuota posterior para decidir una recomendación pasada. Sin muestra suficiente no se presentan probabilidades calibradas como tales.

Resumen semanal: lunes después de las 08:00 Colombia, sobre liquidaciones de la semana anterior, con desglose por deporte/liga/mercado.

## Horarios y ejecución manual

Todo el sistema usa America/Bogota:

- `0 13 * * *`: reporte a las 08:00 Colombia.
- `0 */3 * * *`: comandos, liquidación y estadísticas cada tres horas UTC.
- `*/15 * * * *`: procesa comandos y revisa cuotas únicamente para partidos dentro de la ventana previa al inicio. Sin partidos elegibles no consulta cuotas.

Los cambios de código/configuración en la rama por defecto también ejecutan tests, procesan comandos y revisan cuotas aplicables. Los commits de la rama `data` no disparan ese evento, evitando bucles de persistencia.

Si un temporizador automático arranca después de las 08:00 y falta el reporte de ese día, recupera la generación diaria. Una alerta de fallos independiente de las dependencias y de config.yaml identifica la etapa que falló; no requiere que el código principal haya logrado arrancar.

GitHub puede retrasar o agrupar ejecuciones programadas; esto no es un servidor 24/7 ni garantiza el instante exacto antes del inicio. Los comandos recibidos mientras no corre un job quedan pendientes en Telegram.

Actions → **Sportsvalue bot** → Run workflow → acción `daily`, `commands` o `monitor`. No se necesita mantener encendido el computador. El programador local permanece desactivado.

Para desarrollo con Python 3.12 en Linux/WSL:

```bash
python -m pip install -e '.[test]'
python -m pytest -q
python scripts/scan_secrets.py
```

`scripts/run_bot.py` opera contra la rama data y se ejecuta desde Actions. Los tests integrales utilizan fuentes y Telegram simulados en estados aislados; no crean apuestas ficticias en la cuenta real. El workflow publica el reporte como resumen y artefacto, y envía una alerta corta si falla.

## Accesos y evidencia pendientes

El saldo real de 50.000 COP ya quedó registrado y confirmado por Telegram. ODDS_API_KEY ya está guardada en GitHub Secrets y verificada desde Actions: Premier League y LaLiga respondieron correctamente. La validación histórica ya se ejecutó: ninguna liga superó el filtro. La muestra prospectiva inicial sigue siendo insuficiente para recalibrar; no es necesario esperar esa muestra si una futura validación histórica independiente cumple los criterios. El modo real no sustituye esos criterios.

La comprobación en producción puede verificar datos disponibles, Telegram, persistencia y comandos de consulta. Registrar una apuesta realmente tomada y su resultado requiere la declaración del usuario; no se insertan ejemplos ficticios como apuestas reales para completar una prueba.

[Verificación actual, runs y pasos pendientes](reports/real-mode-verification.md). El documento anterior `reports/actions-setup.md` conserva hitos de la configuración previa.

Último backtest verificado: [98 tests aprobados](https://github.com/estebanfdogm/codex/actions/runs/46811096585), 40 CSV y 14.359 partidos. Ninguna liga 1X2 habilitada. Informe por liga, intervalos y calibración en [reports/backtest.md](reports/backtest.md).

Integración diaria posterior: [99 tests aprobados y ejecución correcta](https://github.com/estebanfdogm/codex/actions/runs/46811751093), 492 requests restantes; saldo real conservado.
