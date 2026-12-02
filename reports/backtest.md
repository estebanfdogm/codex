# Backtest histórico — 1X2

[Run verificado](https://github.com/estebanfdogm/codex/actions/runs/46811096585): 98 tests aprobados. 40 CSV, 14.359 partidos; árbol de caché idéntico al de la ejecución anterior. Resumen confirmado por Telegram. Los históricos no consumieron créditos de The Odds API; último saldo observado: 496 requests. El bankroll real de 50.000 COP permanece separado y sin cambios.

Desarrollo: 2018-07-01 a 2021-07-01 (exclusivo). Prueba final: 2021-07-01 a 2025-05-25.
Modelo Poisson-Elo con actualización diaria: todas las predicciones del día se calculan antes de incorporar sus resultados. Cuotas PS previas al cierre para probabilidades no-vig, B365 previas al cierre para el precio simulado; PSC solo para medir CLV.
Las cuotas previas al cierre del archivo no son necesariamente la primera cuota de apertura y no tienen hora de observación. No son precios ejecutados en Betplay. Se excluyen datos desde el 23/07/2025 por la incidencia de Pinnacle documentada por la fuente.
Bootstrap por bloques de semana: 3000 réplicas; cada IC 99.5%, Bonferroni para cobertura familiar 95% en ROI y CLV de las cinco ligas. Intervalos condicionales a las apuestas simuladas; no se reentrena el modelo en cada réplica.

| Liga | Mercado | Apuestas | ROI / yield | IC ROI | DD máx. atribuido | CLV justo | IC CLV | Log-loss | Brier | ECE | Habilitada |
|---|---|---:|---:|---|---:|---:|---|---:|---:|---:|---|
| Premier League | 1X2 | 121 | -14.78% | -45.39% / 14.89% | 29.76% | -6.44% | -8.06% / -4.81% | 0.9509 | 0.5637 | 0.86% | No |
| LaLiga | 1X2 | 0 | N/D | N/D / N/D | 0.00% | N/D | N/D / N/D | 0.9658 | 0.5737 | 1.58% | No |
| Serie A | 1X2 | 0 | N/D | N/D / N/D | 0.00% | N/D | N/D / N/D | 0.9724 | 0.5795 | 1.28% | No |
| Bundesliga | 1X2 | 0 | N/D | N/D / N/D | 0.00% | N/D | N/D / N/D | 0.9851 | 0.5866 | 1.07% | No |
| Ligue 1 | 1X2 | 0 | N/D | N/D / N/D | 0.00% | N/D | N/D / N/D | 0.9868 | 0.5881 | 1.07% | No |

CLV justo = cuota tomada × probabilidad no-vig del cierre Pinnacle − 1. ROI y yield = beneficio / volumen apostado. DD atribuido: curva de contribución de esa liga al portfolio con saldo inicial de 50.000 COP. Métricas probabilísticas sobre todos los partidos predecibles, no solo los apostados.
Portfolio: 121 apuestas; saldo final 38,736.00 COP; DD 29.76%.

## Habilitación

Ninguna liga/mercado supera el filtro histórico.
- Premier League: peso propio 25%, Pinnacle 75%; muestra 121 < 300; cierres insuficientes; ROI no positivo; IC ROI incluye cero o negativos; CLV no positivo; IC CLV incluye cero o negativos
- LaLiga: peso propio 10%, Pinnacle 90%; muestra 0 < 300; cierres insuficientes; menos de 30 semanas con apuestas; ROI no positivo; IC ROI incluye cero o negativos; CLV no positivo; IC CLV incluye cero o negativos
- Serie A: peso propio 0%, Pinnacle 100%; muestra 0 < 300; cierres insuficientes; menos de 30 semanas con apuestas; ROI no positivo; IC ROI incluye cero o negativos; CLV no positivo; IC CLV incluye cero o negativos
- Bundesliga: peso propio 0%, Pinnacle 100%; muestra 0 < 300; cierres insuficientes; menos de 30 semanas con apuestas; ROI no positivo; IC ROI incluye cero o negativos; CLV no positivo; IC CLV incluye cero o negativos
- Ligue 1: peso propio 0%, Pinnacle 100%; muestra 0 < 300; cierres insuficientes; menos de 30 semanas con apuestas; ROI no positivo; IC ROI incluye cero o negativos; CLV no positivo; IC CLV incluye cero o negativos

## Ajustes sin reutilizar la prueba final

Se prueban los pesos propios 0.5, 0.25, 0.1, 0.0 en desarrollo. Si no pasan ROI/CLV, se elige menor log-loss de desarrollo. Ese peso se congela y se prueba una sola vez en el holdout. No se sigue buscando hasta obtener un resultado positivo en ese mismo holdout.

| Liga | Peso propio | Apuestas desarrollo | ROI desarrollo | CLV desarrollo | Log-loss desarrollo |
|---|---:|---:|---:|---:|---:|
| Premier League | 50% | 103 | 4.09% | -3.96% | 0.9592494398617343 |
| LaLiga | 50% | 86 | -22.96% | -5.13% | 0.989240847439772 |
| Serie A | 50% | 85 | -15.94% | -5.98% | 0.9569320497095698 |
| Bundesliga | 50% | 46 | 7.10% | -6.98% | 0.9865835089802082 |
| Ligue 1 | 50% | 102 | -17.64% | -5.06% | 1.0047534540130807 |
| Premier League | 25% | 62 | 18.41% | -6.34% | 0.9567299179243125 |
| LaLiga | 25% | 60 | -22.67% | -3.25% | 0.9857262676366564 |
| Serie A | 25% | 54 | -19.36% | -3.80% | 0.9505178478874076 |
| Bundesliga | 25% | 32 | 20.82% | -9.26% | 0.9794264656135644 |
| Ligue 1 | 25% | 57 | -3.96% | -4.33% | 0.9979510905059572 |
| Premier League | 10% | 2 | -100.00% | 4.49% | 0.9568486902735829 |
| LaLiga | 10% | 5 | 34.00% | -12.40% | 0.9849192674289555 |
| Serie A | 10% | 3 | 3.33% | -6.93% | 0.9481449887017768 |
| Bundesliga | 10% | 2 | 175.00% | -10.79% | 0.9763258346669713 |
| Ligue 1 | 10% | 6 | -41.67% | 4.56% | 0.9953275464779845 |
| Premier League | 0% | 0 | N/D | N/D | 0.9575839118525622 |
| LaLiga | 0% | 0 | N/D | N/D | 0.9849322234282952 |
| Serie A | 0% | 0 | N/D | N/D | 0.9471491063357428 |
| Bundesliga | 0% | 0 | N/D | N/D | 0.9747496774934742 |
| Ligue 1 | 0% | 2 | 75.00% | 9.46% | 0.9941718231906052 |

## Calibración en prueba final

| Liga | Bin | N | Probabilidad media | Frecuencia observada |
|---|---:|---:|---:|---:|
| Premier League | 0 | 238 | 7.05% | 5.46% |
| Premier League | 1 | 778 | 15.66% | 17.10% |
| Premier League | 2 | 1587 | 25.16% | 24.89% |
| Premier League | 3 | 577 | 34.92% | 34.84% |
| Premier League | 4 | 426 | 44.70% | 44.37% |
| Premier League | 5 | 348 | 55.16% | 56.32% |
| Premier League | 6 | 241 | 65.17% | 62.66% |
| Premier League | 7 | 168 | 74.57% | 72.62% |
| Premier League | 8 | 92 | 84.30% | 88.04% |
| Premier League | 9 | 6 | 91.22% | 100.00% |
| LaLiga | 0 | 123 | 7.71% | 6.50% |
| LaLiga | 1 | 657 | 15.73% | 13.70% |
| LaLiga | 2 | 1594 | 25.74% | 24.65% |
| LaLiga | 3 | 936 | 33.67% | 33.33% |
| LaLiga | 4 | 482 | 44.78% | 47.51% |
| LaLiga | 5 | 352 | 54.92% | 56.82% |
| LaLiga | 6 | 216 | 64.57% | 68.98% |
| LaLiga | 7 | 117 | 74.04% | 79.49% |
| LaLiga | 8 | 38 | 82.87% | 81.58% |
| Serie A | 0 | 105 | 7.86% | 7.62% |
| Serie A | 1 | 698 | 15.87% | 13.75% |
| Serie A | 2 | 1648 | 25.74% | 26.27% |
| Serie A | 3 | 722 | 33.90% | 32.83% |
| Serie A | 4 | 448 | 44.64% | 43.97% |
| Serie A | 5 | 393 | 54.86% | 58.02% |
| Serie A | 6 | 223 | 64.99% | 67.26% |
| Serie A | 7 | 125 | 73.82% | 72.00% |
| Serie A | 8 | 27 | 82.22% | 88.89% |
| Bundesliga | 0 | 131 | 7.23% | 7.63% |
| Bundesliga | 1 | 550 | 15.77% | 15.82% |
| Bundesliga | 2 | 1340 | 25.37% | 26.72% |
| Bundesliga | 3 | 522 | 34.66% | 33.72% |
| Bundesliga | 4 | 415 | 44.37% | 44.34% |
| Bundesliga | 5 | 254 | 54.80% | 50.39% |
| Bundesliga | 6 | 179 | 64.68% | 63.69% |
| Bundesliga | 7 | 113 | 74.37% | 74.34% |
| Bundesliga | 8 | 51 | 84.29% | 82.35% |
| Bundesliga | 9 | 3 | 91.30% | 100.00% |
| Ligue 1 | 0 | 79 | 7.69% | 5.06% |
| Ligue 1 | 1 | 581 | 15.83% | 14.97% |
| Ligue 1 | 2 | 1623 | 25.65% | 26.37% |
| Ligue 1 | 3 | 621 | 34.33% | 32.85% |
| Ligue 1 | 4 | 450 | 44.71% | 43.56% |
| Ligue 1 | 5 | 336 | 54.61% | 55.95% |
| Ligue 1 | 6 | 207 | 65.00% | 66.18% |
| Ligue 1 | 7 | 96 | 73.64% | 76.04% |
| Ligue 1 | 8 | 27 | 83.43% | 85.19% |

## Reglas y procedencia

{"edge_min": 0.05, "kelly_fraction": 0.25, "max_bet_fraction": 0.02, "max_daily_fraction": 0.05, "max_daily_bets": 5, "odds_min": 1.5, "odds_max": 3.5, "min_bet_cop": 500, "max_bet_cop": 1000, "stake_step_cop": 100, "max_daily_loss_fraction": 0.05, "max_weekly_loss_fraction": 0.1}

Mínimo configurable 300 apuestas y cierres, al menos 30 semanas; límites inferiores de ambos IC > 0. El mínimo de apuesta configurado es un parámetro del usuario, no una comprobación de las condiciones actuales de Betplay.
Stakes en centavos internos; Kelly fraccional elevado al mínimo solo si caben todos los topes. Las pérdidas diarias/semanales y la exposición pendiente reservan presupuesto. Un único bankroll de 50.000 COP para todas las ligas, sin recapitalizar.
Los archivos y sus SHA-256 se conservan en research/football-data/manifest.json en la rama data. Backtest.json conserva métricas, calibración, configuración y decisiones. No se mezclan apuestas simuladas con el diario real.

[Descripción de columnas y calidad de cuotas](https://www.football-data.co.uk/data.php) · [Notas del CSV](https://www.football-data.co.uk/notes.txt)

## Integración diaria final

[Run diario verificado](https://github.com/estebanfdogm/codex/actions/runs/46811751093): éxito, **99 tests aprobados**, escaneo de 437 objetos Git sin coincidencias. Se corrigió el lector diario para aceptar los años de dos dígitos de LaLiga 2017/18; el backtest ya los admitía y sus resultados no cambian. El bot reutilizó la caché, mantuvo 50.000 COP reales, cero apuestas y mostró:

```text
Hoy no hay apuestas con valor
Ninguna liga/mercado supera el filtro histórico.
Cuotas: 492 requests restantes.
```
