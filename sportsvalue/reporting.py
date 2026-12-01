"""Spanish Markdown reports; all times Colombia. Text inputs are escaped."""
import html


def text(value):
    return html.escape(str(value)).replace('\n',' ').replace('\r',' ').replace('|','&#124;').replace('*','&#42;').replace('`','&#96;')


def cop(value):
    return 'N/D' if value is None else f"{value:,.0f}".replace(',','.')+' COP'


def render(at, allocation, metadata=None, diagnostics=(), settled=()):
    from .ledger import aware
    at=aware(at)
    metadata=metadata or {}
    status=allocation.get('status',{})
    tickets=allocation.get('tickets',[])+allocation.get('conditional',[])
    lines=[f'# Reporte diario — {at:%Y-%m-%d}', '',
           f'Generado: {at:%H:%M} — America/Bogota. **PAPER: dinero ficticio.**', '',
           '**Ninguna apuesta está garantizada.** No se accede a tu cuenta ni se colocan apuestas.', '']
    if not tickets:
        lines+=['## Hoy no apostar','', 'No hay selecciones que cumplan todos los controles de datos, validación y riesgo.', '']
    for i,t in enumerate(tickets,1):
        key=(t['events'][0],t['selections'][0]); m=metadata[key]
        kickoff=aware(m['commence_time'])
        p=t['probability']; minimum=t['minimum_odds']; quote=t.get('odds',minimum)
        stake=t.get('stake_cop',t['stake_at_minimum_cop'])
        edge=p*quote-1
        sport=text(m['sport_label']); league=text(m['league_label'])
        lines += [f'## {i}. {text(m["home"])} vs. {text(m["away"])}', '',
                  f'- Hora Colombia: {kickoff:%Y-%m-%d %H:%M}. Deporte: {sport}; competición: {league}.',
                  f'- Mercado y selección exactos: **{text(m["market_label"])} → {text(m["selection_label"])}**.',
                  f'- Cómo buscarla en Betplay: Deportes → {sport} → {league} → partido → {text(m["market_label"])} → {text(m["selection_label"])}.',
                  '- La ruta es orientativa: no se ha verificado la interfaz actual de Betplay. Si el mercado o las reglas no coinciden, no apostar.',
                  f'- **Apuesta solo si Betplay paga al menos {minimum:.2f} y como máximo 3.50.** Si baja de ese mínimo, no apostar.',
                  f'- Stake paper sugerido: **{cop(stake)}**'+(' al precio mínimo; confirmar cuota antes de registrar.' if t['conditional'] else f' a cuota {quote:.2f} informada por CSV.'),
                  f'- Probabilidad estimada: {p:.1%}. Edge '+('al mínimo' if t['conditional'] else 'a cuota informada')+f': {edge:.1%}. Confianza: {text(m["confidence"])}.',
                  f'- Por qué: {text(m["explanation"])}', '']
    lines += ['## Resumen del día', '',f'- Selecciones: {len(tickets)}.',
              f'- Nueva exposición máxima propuesta: {cop(allocation.get("maximum_planned_exposure_cop",0))}.',
              f'- Exposición ya pendiente antes de este reporte: {cop(status.get("exposure_cop"))}.',
              f'- Riesgo total máximo (pendiente + propuesto): {cop(status.get("exposure_cop",0)+allocation.get("maximum_planned_exposure_cop",0))}.',
              f'- Bankroll paper acumulado: {cop(status.get("balance_cop"))}; disponible: {cop(status.get("available_cop"))}.',
              f'- ROI liquidado: {status.get("roi",0):.1%}; drawdown: {status.get("drawdown",0):.1%}.',
              f'- Pérdida diaria: {cop(status.get("daily_loss_cop"))}; semanal: {cop(status.get("weekly_loss_cop"))}.',
              f'- Paper obligatorio hasta: {text(status.get("paper_until","sin inicializar"))}.',
              '- Combinadas: bloqueadas hasta validar su rendimiento conjunto.',
              '- Los umbrales sin cuota confirmada no se registran como apuestas.', '', '## Resultados actualizados', '']
    lines += [f'- {text(s)}' for s in settled] or ['- No se liquidaron nuevos tickets. Los pendientes sin resultado verificable conservan su exposición.']
    if diagnostics:
        lines+=['','## Estado de los datos','']+[f'- {text(d)}' for d in diagnostics]
    return '\n'.join(lines)+'\n'
