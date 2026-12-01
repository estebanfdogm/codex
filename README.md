# Sportsvalue

## Reportes de prueba diarios activos

El reporte incorpora hasta tres **pronósticos experimentales de seguimiento** nuevos por día, usando partidos próximos publicados e histórico anterior al día de decisión. Muestra selección 1X2, horario de Colombia, probabilidad sin calibración reciente y cuota de referencia del CSV cuando existe. Se elige por mayor probabilidad del modelo, no por rentabilidad demostrada. Las cuotas se publican por tandas y no son precios en vivo ni de Betplay. Un umbral matemático de cuota no demuestra valor real. No se habilitan recomendaciones validadas, stakes ni combinadas.

Los pronósticos se guardan antes del partido en `sportsvalue-paper-study`, separado del diario y de su bankroll, y se comparan con resultados verificados de días anteriores. Se cuentan aciertos/fallos; no se inventa ROI ni CLV sin cuotas ejecutables. Si falta agenda, histórico suficiente o resultados, el reporte muestra la limitación. El modo manual `preview` envía una prueba adicional aunque el informe diario de hoy ya haya sido entregado; mantiene el recibo de la entrega diaria.

Desde el 2 de diciembre de 2026, `daily.yml` ejecuta por defecto el modo **information** a las 08:00 America/Bogota (`0 13 * * *`). Genera un Markdown nuevo en `reports/information/YYYY-MM-DD.md` y lo entrega como documento a Telegram. Incluye pronósticos experimentales para comparar, últimos resultados de Premier/LaLiga y disponibilidad de datos. Sin `ODDS_API_KEY` no ofrece cuotas en vivo ni agenda autenticada; la agenda, las cuotas publicadas y los pronósticos experimentales del CSV se identifican por separado. Los precios inferiores al umbral matemático o fuera del rango se descartan explícitamente como apuesta, conservando solo su pronóstico para comparación. Si una fuente falla, se explica en el informe.

Este modo no abre ni crea el diario de apuestas: conserva el historial, saldo y reloj paper original de Cloud mientras sigue pendiente su migración. Los recibos de entrega se guardan aparte en el artefacto `sportsvalue-information-receipts`; una entrega confirmada no se repite ese día en el siguiente runner. Ante pérdida de recibos o entrega de resultado incierto se requiere revisión; no se garantiza exactamente una entrega frente a cortes de red. El reporte se publica también en el resumen del run y en `daily-reports`.

El modo **journal** sigue disponible solo por ejecución manual tras migrar el diario original. Su bloqueo ante estado ausente se conserva. El programador local sigue desactivado, no se colocan apuestas y no hay transición automática a dinero real. GitHub puede retrasar ejecuciones programadas.

Investigación de apuestas deportivas, informes diarios y simulación paper en Python. No accede a Betplay, no hace scraping y no coloca apuestas. **Ninguna apuesta está garantizada.**

## Estado real de esta entrega

- Bankroll elegido: **100.000 COP ficticios**. Paper por defecto, con al menos 28 días de bloqueo para registros reales. No cambia automáticamente a dinero real.
- Fase 1: backtest exploratorio de Premier y LaLiga, 2.280 partidos históricos. No demuestra rentabilidad consistente; **ningún deporte está habilitado**. Otras ligas, NBA, MLB, tenis y UFC siguen sin datasets ni backtests suficientes.
- Fase 2: cuotas mínimas, Kelly 1/4, topes 2 % por ticket, 5 % diario, 10 % semanal, cinco tickets por día, diario transaccional y exportación CSV. Combinadas exploratorias de dos eventos, bloqueadas para recomendaciones y registros hasta validación conjunta.
- Fase 3: reporte Markdown en español y entrega de documentos por Telegram verificados. El informe diario informativo incluye resultados recientes y estado de las fuentes. El reporte completo con cuotas, probabilidades, stakes y diario requiere completar sus datos y la migración del estado original.
- Fase 4: GitHub Actions activo a las 13:00 UTC, 08:00 America/Bogota, en modo `information`, con seguimiento experimental de pronósticos. Ejecuciones manuales exitosas verificaron generación, entrega, restauración de recibos y conservación de los pronósticos originales. **71 tests aprobados**. El programador local permanece desactivado.

El reporte incluye **selecciones experimentales para comparar**, sin habilitar recomendaciones validadas: Telegram está configurado, pero faltan ODDS_API_KEY, verificación de lesiones/liquidez y deportes validados. No se sustituyen esos requisitos con datos ficticios. Los precios insuficientes se descartan expresamente como apuesta. [Estado verificado y enlaces a los runs](reports/actions-setup.md).

## Instalar y verificar

Requiere Python 3.12+ en Linux/WSL (el bloqueo de archivos usa `fcntl`). Usar el checkout existente; cada tarea Cloud ya está aislada, no hace falta un worktree.

```bash
cd /workspace/codex
python -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/python -m pytest -q
```

## Configuración segura y Telegram

El CLI carga `.env` mediante `python-dotenv`, sin reemplazar variables ya exportadas. `.env`, el diario y datos descargados están ignorados por Git. **Nunca publicar claves ni pegarlas en el chat.** Se pueden definir en los ajustes del entorno o en un `.env` local privado; `.env.example` muestra solo nombres y valores no secretos:

```dotenv
BANKROLL_INITIAL_COP=100000
ODDS_API_KEY=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

1. Obtener una clave de [The Odds API](https://the-odds-api.com/). El plan gratuito puede no cubrir históricos, Pinnacle o todas las ligas. El adaptador no ha sido validado contra el servicio autenticado en esta entrega porque aún no hay clave.
2. Crear tu bot mediante el usuario oficial `@BotFather` de Telegram. Guardar su token en `TELEGRAM_BOT_TOKEN` de forma segura.
3. Abrir tu bot y enviarle `/start`. Con el token configurado, ejecutar `.venv/bin/python scripts/telegram_chat_id.py`: solo consulta IDs de chats privados y no envía mensajes. Guardar el ID devuelto en `TELEGRAM_CHAT_ID`. Si hay varios chats, se requiere identificar el tuyo sin elegir otro destinatario automáticamente.
4. Generar y, si está configurado, entregar un reporte:

```bash
.venv/bin/python -m sportsvalue daily --deliver
```

El reporte queda en `reports/daily/YYYY-MM-DD.md` incluso si faltan datos o falla Telegram. Una entrega confirmada se registra y no se repite ese día. Si falla, el comando termina con código 2 y permite reintentar; un fallo de red después de que Telegram reciba el documento puede hacer incierto el resultado, por lo que no se garantiza entrega exactamente una vez. Nunca se imprimen URLs con claves ni errores crudos de esos proveedores.

### Configurar exclusivamente desde GitHub Actions

No se necesita ejecutar Python ni un programador en tu equipo. En Actions → **Verify configuration** → Run workflow, usar primero `tests`. Este workflow no inicializa el diario de producción.

Crear el bot con el usuario oficial [@BotFather](https://t.me/BotFather), enviar `/newbot` y seguir sus indicaciones. Guardar el token directamente en Settings → Secrets and variables → Actions como `TELEGRAM_BOT_TOKEN`; nunca en chats, commits ni URLs del navegador. Guardar también `ODDS_API_KEY`.

Enviar `/start` a tu bot. Ejecutar **Verify configuration** con `providers` y tu propio usuario de Telegram (sin @) en `telegram_username`. Se comprueba `getMe`, un `/start` del usuario exacto, un único chat privado, `getChat` y la autenticación de Odds API. Si hay varios destinatarios, se detiene sin elegir ni enviar. El ID se enmascara en logs y se envía únicamente al chat verificado: copiarlo desde ese mensaje directamente al secreto `TELEGRAM_CHAT_ID`. Un teléfono no es un chat ID. Volver a ejecutar `providers` confirma que el secreto coincide.

**Daily paper report** está activo en modo `information` y puede ejecutarse manualmente en ese modo para probar la información diaria sin tocar el diario. Elegir `journal` únicamente después de verificar la migración del diario previo. En ese modo, un estado Telegram distinto de `sent` o `already_sent` hace fallar el workflow y conserva los artefactos para reintentar sin reiniciar el bankroll. El workflow no puede recuperar por sí solo el diario de otros equipos.

El reporte publicado del 1 de diciembre documenta un diario anterior con paper obligatorio hasta `2026-12-29T13:03:58.474243-05:00`. Por ello Actions rechaza crear un diario nuevo mientras no se migre el original de Cloud (`/workspace/codex/data/journal/ledger.sqlite3`, junto con los recibos de `data/runtime/`). Ese bloqueo conserva el saldo y el reloj; no se debe sortear borrando artefactos o reportes. La opción `telegram` de **Verify configuration** permite verificar únicamente Telegram mientras se obtiene acceso a Odds API, sin tocar el diario. Cuando `TELEGRAM_CHAT_ID` ya coincide, también envía como documento una copia identificada del reporte publicado de hoy, si existe; esto prueba el transporte, sin sustituir una nueva ejecución diaria.

## Automatización local (alternativa, desactivada)

La configuración actual usa `SPORTSVALUE_LOCAL_SCHEDULER=0`: el lanzador no inicia procesos. Solo si se abandona GitHub como anfitrión, establecer `SPORTSVALUE_LOCAL_SCHEDULER=1` y revisar la migración del diario antes de iniciar.

```bash
.venv/bin/python scripts/start_scheduler.py
```

El lanzador evita instancias duplicadas. Registros: `data/runtime/scheduler.log`; PID: `data/runtime/scheduler.pid`. Programa las 08:00 de Colombia y recupera la ejecución del día al arrancar después de esa hora si no existe una ejecución guardada. Revisa cada 30 segundos; no promete precisión al segundo. El programador genera un archivo una vez por día; si Telegram no está configurado, guarda ese estado y no hace envíos repetidos. Tras añadir credenciales puedes ejecutar `daily --deliver` manualmente para entregar el reporte de hoy.

**Cloud debe estar encendido**. El proceso no sobrevive al apagado: las instrucciones de arranque del entorno guardadas indican cómo relanzarlo. Para detener solo este programador, verificar primero el PID y su comando con `ps`, después enviar SIGTERM a ese PID. No detener servicios del sistema. No operar dos anfitriones distintos con diarios independientes como si fueran una sola cuenta.

## Automatización en GitHub Actions

El archivo `.github/workflows/daily.yml` contiene schedule `0 13 * * *` y ejecución manual `workflow_dispatch`. GitHub puede retrasar ejecuciones programadas y desactivar schedules por inactividad; el horario es el solicitado, no un SLA.

Configuración publicada en la rama por defecto `Proyectos-de-estudios`: `BANKROLL_INITIAL_COP=100000`, `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` guardados en los ajustes de GitHub. El destinatario privado y la entrega del documento se verificaron en Telegram. No se requiere mantener encendido el computador ni Cloud.

Cada ejecución programada prueba el código, genera el informe `information`, entrega el documento si no existe recibo de hoy y sube `sportsvalue-information-receipts` y `daily-reports`. Se comprobaron dos runners reales: el primero envió el documento y el segundo restauró el recibo y marcó `already_sent`. Ambos terminaron correctamente con 67 tests aprobados. [Reporte generado](https://github.com/estebanfdogm/codex/actions/runs/46752545246#summary-143019298527) · [Comprobación de persistencia](https://github.com/estebanfdogm/codex/actions/runs/46752731089).

El modo manual `journal` conserva su restauración de `sportsvalue-state`, saldo y reloj. Sigue pendiente migrar el diario original de Cloud y configurar ODDS_API_KEY para completar ese modo. Si falta o se corrompe el diario, falla en lugar de reiniciar saldo. No realiza commits automáticos ni escribe en Betplay. La retención de artefactos es de hasta 90 días según las políticas del repositorio; conservar respaldos del estado original.

## Registro y bankroll

```bash
.venv/bin/python -m sportsvalue journal init --bankroll 100000
.venv/bin/python -m sportsvalue journal status
```

El diario se inicializa automáticamente en el primer `daily` con `BANKROLL_INITIAL_COP` explícito. Reinicializar no reemplaza saldo ni reloj. `data/journal/ledger.sqlite3` es la fuente de verdad; `bets.csv` es una vista regenerable. Respaldar la carpeta completa.

Ejemplo **sintético**, que agrega realmente una apuesta ficticia al diario elegido (usar uno aparte):

```bash
.venv/bin/python -m sportsvalue journal --directory data/demo record --help
.venv/bin/python -m sportsvalue journal --directory data/demo init --bankroll 100000
.venv/bin/python -m sportsvalue journal --directory data/demo record --id demo-1 --event evento-ficticio --market 'Ganador A' --odds 2.00 --stake 1000
.venv/bin/python -m sportsvalue journal --directory data/demo settle --id demo-1 --result loss --closing 1.90
```

`win/loss/void` son los resultados admitidos. El modo por defecto es paper; `--mode manual` solo registra apuestas que el usuario hizo por su cuenta, y está bloqueado los primeros 28 días. Los saldos paper/manual se separan. El registro no certifica el valor del ticket. CLV = cuota tomada / cuota de cierre − 1; sin cierre queda vacío.

Los topes diarios/semanales usan pérdida bruta realizada (ganancias no la compensan), saldo al inicio del período y toda exposición abierta. Semana de lunes a domingo, America/Bogota. Tickets liquidados o anulados cuentan para el máximo de cinco registros del día. Un evento no puede repetirse si sigue abierto o ya se registró ese día. El planificador tampoco suma combinadas sobre selecciones individuales.

## Cuotas Betplay y selección automática

La modalidad predeterminada produce un **umbral condicional** sin consultar Betplay. Tú compruebas manualmente que paga al menos esa cuota. El edge debe superar estrictamente el 5 %, con cuota 1,50–3,50. Stake provisional al precio mínimo; no se registra hasta disponer de cuota confirmada.

Opcionalmente se acepta CSV actualizado hoy en Colombia:

```csv
partido,mercado,cuota
soccer_epl/ID_DEL_PROVEEDOR,1X2: NOMBRE_EXACTO_DEL_EQUIPO,2.10
```

```bash
.venv/bin/python -m sportsvalue daily --betplay-csv data/betplay.csv --deliver
```

El partido usa el identificador canónico `sport/event-id` de la API para impedir confundir eventos homónimos; no se emparejan nombres ambiguos. El campo mercado incluye la selección. Un empate usa `1X2: Draw`. El planificador solo registra tickets paper cotizados que superan todos los filtros; la ruta de cuotas mínimas no requiere CSV diario.

El pipeline actual usa The Odds API y resultados públicos de Premier/LaLiga para pronósticos exploratorios. Se exigen cuotas completas y recientes (máximo una hora), Pinnacle y otra casa, nombres emparejados explícitamente, resultados de días anteriores y entrenamiento suficiente/reciente. **Todavía no hay proveedores verificados de lesiones/liquidez**, por lo que esos indicadores permanecen falsos y no se generan recomendaciones aunque se añada una clave. No se activan deportes editando un ROI aislado. Las instrucciones Betplay son orientativas; no se ha inspeccionado su interfaz actual.

## Liquidación automática y límites

`daily` consulta resultados cuando hay tickets paper pendientes identificables por API. Actualmente solo admite 1X2 de Premier/LaLiga, eventos `soccer_epl/ID` o `soccer_spain_la_liga/ID` y mercados `1X2: EQUIPO_EXACTO` / `1X2: Draw`.

Solo liquida partidos finalizados con dos marcadores enteros y nombres coincidentes. No infiere anulaciones ni usa marcadores parciales; no liquida automáticamente dinero real, combinadas, eliminatorias con prórroga ni mercados no soportados. Scores API cubre hasta los últimos tres días: tickets sin resultado verificable siguen abiertos y requieren revisión. No se inventa CLV: recopilar cierre verificable sigue pendiente.

## Investigación y reproducibilidad

```bash
.venv/bin/python -m sportsvalue backtest
.venv/bin/python -m sportsvalue odds --sport soccer_epl --output data/odds.json
```

El segundo comando consume cuota API. El primero reproduce el estudio de temporadas 2022/23 (entrenamiento), 2023/24 (validación) y 2024/25 (prueba). Los parámetros se fijaron antes de ejecutar. Se predicen todos los partidos de un día antes de actualizar el modelo. Se exigen 200 partidos previos de liga y cinco por equipo. Las métricas incluyen log-loss, Brier multiclase (suma, rango 0–2), ECE y tablas de calibración.

El ROI de referencia usa B365, nunca Betplay, y no incorpora impuestos ni ejecución. El archivo histórico no certifica el timestamp de las cuotas: el análisis es exploratorio y no demuestra un backtest ejecutable libre de fuga en las cuotas. Resultados en `reports/phase1.md`, detalle en `reports/results.json`; datos y hashes de procedencia en `data/`. Conservar los CSV originales porque el proveedor puede revisarlos. El pipeline diario puede refrescar la temporada actual, pero no reoptimiza ni habilita modelos automáticamente.

Fuentes: https://www.football-data.co.uk/data.php , https://www.football-data.co.uk/notes.txt , https://the-odds-api.com/liveapi/guides/v4/ . Revisar sus condiciones antes de redistribuir datos.
