# Fases 3 y 4 — resultado de implementación

- Reporte diario Markdown implementado y generado con 100.000 COP ficticios.
- Telegram: envío de documento, errores sin exponer claves y recibo de entrega para evitar repeticiones confirmadas. Probado con transporte simulado; no se ha enviado a Telegram real porque faltan token y chat ID.
- Programador local implementado y arrancado para las 08:00 America/Bogota. Evita instancias duplicadas y recupera un día perdido al arrancar. Solo funciona con Cloud encendido.
- Workflow GitHub Actions preparado a las 13:00 UTC. Aún no publicado ni ejecutado en GitHub. Restaura el diario desde artefactos y falla ante estado perdido/corrupto; pruebas locales de esas rutas.
- Liquidación API automática implementada para tickets paper 1X2 identificables de Premier/LaLiga, hasta tres días hacia atrás. Datos parciales, desconocidos o ambiguos conservan exposición pendiente. No se inventan cierres ni CLV.
- Pipeline exploratorio diario de fútbol integrado, con entrenamiento histórico y cuotas recientes. No verificado con API autenticada sin clave.
- Configuración reutilizable y requisitos de variables/secretos guardados como borrador del entorno. Guardar un borrador no publica ni aplica credenciales.

## Estado actual

**Hoy no apostar.** ODDS_API_KEY ausente. TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID ausentes. Ningún deporte validado para recomendar. Lesiones y liquidez todavía carecen de fuentes verificadas. Combinadas bloqueadas por falta de backtest conjunto.

El reporte local está en `reports/daily/2026-12-01.md`. Las pruebas sintéticas verifican funcionamiento técnico; no son evidencia de rentabilidad. Ninguna apuesta está garantizada.

## Activación pendiente

Introducir las credenciales de forma segura en los ajustes del entorno; revisar y guardar el borrador y publicar el entorno para conservar su configuración. Reintentar `daily --deliver` después de que los valores estén disponibles. Para operar fuera de Cloud, publicar el workflow en la rama por defecto, configurar variables/secretos en GitHub y comprobar un run manual. Elegir un solo anfitrión y preservar el diario al migrar.

## Migración a solo GitHub (1 de diciembre de 2026)

Código y workflow publicados en la rama por defecto `Proyectos-de-estudios`. Programador local detenido y desactivado mediante `SPORTSVALUE_LOCAL_SCHEDULER=0`. No hay apuestas registradas que transferir. La primera ejecución remota iniciará su propio período paper de 28 días con 100.000 COP ficticios; los runs posteriores conservan ese reloj. Faltan secretos de Telegram/cuotas y verificar un run remoto. La integración usada desde Cloud no tiene permisos para administrar secretos/variables de Actions (HTTP 403). El teléfono proporcionado por el usuario no se usa como chat_id ni se almacena en el código.
