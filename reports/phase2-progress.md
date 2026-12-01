# Fase 2 — valor y registro del bankroll

**Hoy no apostar:** ningún deporte tiene todavía validación suficiente para recomendaciones. Ninguna apuesta está garantizada.

## Implementado y probado

- Cuotas mínimas de 0,01 en 0,01, edge estrictamente >5 %, cuota permitida 1,50–3,50.
- Kelly al 25 %, máximo 2 % del saldo por ticket y asignación de portafolio dentro del presupuesto restante.
- Planificador de apuestas simples, máximo cinco tickets al día, descontando registros existentes. No registra como apuesta una condición sin cuota confirmada.
- Importación de cuotas mediante CSV `partido,mercado,cuota`; el mercado debe incluir la selección exacta. Datos inválidos o duplicados se rechazan. No hay scraping.
- Registro transaccional SQLite y vista CSV regenerable con fecha, evento, mercado, cuota, stake COP, modo, resultado, P/L, ROI acumulado, drawdown y CLV. El diario no coloca apuestas.
- Liquidación explícita win/loss/void, idempotente y sin permitir cambios contradictorios. CLV = cuota tomada / cuota de cierre − 1; queda vacío sin cierre informado.
- Saldo realizado, saldo disponible y exposición pendiente separados. Ganancias no cuentan antes de liquidar.
- Límites diarios 5 % y semanales 10 % del saldo al inicio del período. Se usa **pérdida bruta realizada** (ganancias no compensan pérdidas para levantar el freno), más toda exposición abierta. Es una política conservadora. Semana de lunes a domingo, zona America/Bogota. Un ticket que pierde en otra fecha consume el presupuesto al liquidarse.
- Máximo cinco registros por día y modo, incluso si ya fueron liquidados o anulados; bloqueo de exposición al mismo evento mientras siga abierto o durante el mismo día.
- Paper por defecto, bloqueo de registros manuales de dinero real durante 28 días desde la inicialización. Después el modo paper continúa por defecto: no hay cambio automático a real. Paper y manual mantienen cuentas independientes, cada una partiendo del bankroll configurado.
- Reinicializar no cambia saldo inicial ni reinicia el reloj paper. No se admiten operaciones con fecha anterior a entradas existentes.

## Combinadas

Se conserva la exploración de dos eventos distintos con cota inferior de Frechet, sin suponer independencia. Las combinadas **no se habilitan ni se registran** hasta validar rendimiento conjunto. La cota depende de estimaciones marginales correctas y no equivale a una probabilidad calibrada. Los tests verifican el bloqueo.

## Límites de esta entrega

Los indicadores de elegibilidad, datos suficientes, lesiones y liquidez están desactivados por defecto: faltan fuentes verificadas que los activen. El planificador es una API Python probada y aún no está conectado al adaptador de cuotas actuales ni a un modelo diario. El CLI permite gestionar el diario manualmente; registrar allí una apuesta no certifica que exista valor.

La liquidación actual recibe resultados explícitos por comando. La actualización automática desde APIs se mantiene pendiente. No hay tarea diaria, envío a Telegram/correo ni reporte diario completo todavía; corresponden a fases 3 y 4. El CSV puede regenerarse con `journal export`; SQLite es la fuente de verdad. Conservar toda la carpeta del diario para respaldos.

Las pruebas usan datos sintéticos identificados como tales para verificar contabilidad y límites. No aportan evidencia de rentabilidad deportiva.
