import argparse
from datetime import date
import json
import logging
from pathlib import Path
from .data import football_archive, fetch_odds
from .backtest import evaluate
from .journal_cli import add_commands, run as run_journal


def research(directory, output):
    output = Path(output)
    output.mkdir(parents=True,exist_ok=True)
    results = {}
    lines = ['# Fase 1 — evaluación histórica', '',
             'Ninguna apuesta está garantizada. **Hoy no apostar.**', '',
             'No hay deportes habilitados. Estos resultados son investigación, no recomendaciones.', '',
             'Modelo y mezcla fijados antes de ejecutar: Poisson + Elo; peso propio 50 %, reducido a 25 % si la diferencia supera 15 puntos porcentuales. Pinnacle pesa 3; otras casas 1.', '',
             'Entrenamiento: 2022/23. Validación temporal: 2023/24. Prueba: 2024/25. No se ajustan parámetros usando estos resultados. Actualización expansiva solo con días anteriores; mínimo 200 partidos previos en la liga y 5 por equipo.', '',
             '| Liga / período | N | Log-loss propio / mercado / mezcla | Brier mezcla | ECE mezcla | Apuestas referencia | ROI referencia |',
             '|---|---:|---|---:|---:|---:|---:|']
    for code in ('E0','SP1'):
        events = sum((football_archive(code,s,directory) for s in ('2223','2324','2425')),[])
        for name,start,end in [('validación',date(2023,7,1),date(2024,7,1)),('prueba',date(2024,7,1),date(2025,7,1))]:
            result = evaluate(events,start,end)
            results[f'{code}-{name}'] = result
            m = result['metrics']
            fmt = lambda x: 'N/D' if x is None else f'{x:.4f}'
            roi = result['reference_flat_stake_roi']
            losses = ' / '.join(fmt(m[k]['log_loss']) for k in ('own','market','blend'))
            lines.append(f"| {code} / {name} | {m['blend']['n']} | {losses} | {fmt(m['blend']['brier'])} | {fmt(m['blend']['ece'])} | {result['reference_bets']} | {'N/D' if roi is None else f'{roi:.1%}'} |")
    lines += ['', '## Interpretación y límites', '',
              '- Brier multiclase: suma sobre los tres resultados (rango 0–2). ECE: 10 intervalos sobre todas las probabilidades de clase; las tablas completas están en results.json.',
              '- ROI a stake fijo de una unidad, máximo una selección por partido, edge > 5 %, cuotas 1.50–3.50; no incluye gestión de bankroll, límites diarios, impuestos, comisiones ni restricciones de ejecución.',
              '- Oferta simulada: B365; referencia: Pinnacle, William Hill y Bwin sin margen. No representa Betplay. Solo mercados 1X2 completos con Pinnacle y al menos otra casa.',
              '- Se usan columnas iniciales de cuotas, nunca las columnas de cierre. El proveedor no certifica aquí el instante de captura: no es posible demostrar que las cuotas fueran ejecutables al decidir. Los resultados solo se incorporan en días posteriores.',
              '- No hay información verificada de lesiones, liquidez ni horarios de decisión. No se certifica ausencia de fuga temporal en las cuotas. El modelo no usa forma ni estadísticas posteriores del partido.',
              '- No se declara un deporte rentable por un ROI positivo aislado. Hace falta confirmar con cuotas ejecutables y datos fechados fuera de muestra; no se generan apuestas en esta fase.', '',
              '## Cobertura pendiente', '',
              '| Deporte / competición | Estado |', '|---|---|',
              '| Premier / LaLiga | Backtest exploratorio ejecutado, no habilitado |',
              '| Liga BetPlay / Libertadores / Sudamericana / Champions | Sin histórico normalizado suficiente: descartado provisionalmente |',
              '| NBA / MLB / ATP-WTA | Motor Elo contextual disponible; sin datos ni validación empírica: no habilitado |',
              '| MMA/UFC | Motor Elo base; sin datos ni validación empírica: no habilitado |', '',
              'The Odds API es un adaptador opcional de cuotas actuales. Su histórico puede requerir pago; una clave gratuita no garantiza Pinnacle ni cobertura de todas las ligas. Todavía no integra lesiones o resultados de otros deportes.', '',
              'Las fases 2 (valor/bankroll), 3 (reporte diario) y 4 (automatización a las 08:00 America/Bogota) quedan pendientes de revisión de esta entrega.']
    (output/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
    (output/'phase1.md').write_text('\n'.join(lines)+'\n')
    print(output/'phase1.md')


def main():
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    from dotenv import load_dotenv
    load_dotenv(override=False)
    parser = argparse.ArgumentParser(description='Sportsvalue: paper research and daily reports')
    sub = parser.add_subparsers(dest='command',required=True)
    p = sub.add_parser('backtest')
    p.add_argument('--data',default='data')
    p.add_argument('--output',default='reports')
    p = sub.add_parser('odds')
    p.add_argument('--sport',required=True)
    p.add_argument('--output',default='data/odds.json')
    p=sub.add_parser('daily',help='Generate today paper report')
    p.add_argument('--root',default='.')
    p.add_argument('--deliver',action='store_true')
    p.add_argument('--betplay-csv')
    p=sub.add_parser('daemon',help='Local 08:00 Colombia scheduler')
    p.add_argument('--root',default='.')
    p.add_argument('--deliver',action='store_true')
    add_commands(sub)
    args = parser.parse_args()
    if args.command in {'daily','daemon'}:
        from .daily import run_daily
        from .scheduler import serve
        try:
            if args.command == 'daily':
                result=run_daily(args.root,deliver=args.deliver,quotes_file=args.betplay_csv)
                print(json.dumps(result,ensure_ascii=False,indent=2))
                if result['delivery']=='failed':
                    parser.exit(2,'Report saved, but Telegram delivery failed\n')
            else:
                serve(args.root,args.deliver)
        except (ValueError,OSError) as error:
            parser.exit(1,f'{error}\n')
    elif args.command == 'journal':
        try:
            run_journal(args)
        except (ValueError, OSError) as error:
            parser.exit(1,f'{error}\n')
    elif args.command == 'backtest':
        research(args.data,args.output)
    else:
        try:
            print(f'{fetch_odds(args.sport,args.output)} events saved')
        except (ValueError,RuntimeError) as error:
            parser.exit(1,f'{error}\n')


if __name__ == '__main__':
    main()
