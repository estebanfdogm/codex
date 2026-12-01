"""User-entered bets and a durable Telegram outbox; never places bets."""
import csv
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from decimal import InvalidOperation
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from .ledger import aware


def cents(value):
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('Monto inválido') from None
    if not amount.is_finite() or amount < 0 or amount > Decimal('1e12'):
        raise ValueError('Monto inválido')
    return int((amount*100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def initial_state():
    return {'schema':1, 'offset':0, 'predictions':{}, 'bets':{}, 'accounts':{'real':[], 'paper':[]}, 'outbox':{}, 'cache':{}, 'disabled':{}, 'calibration':{}, 'audit':[]}


def short_id(pick):
    return hashlib.sha256(pick['id'].encode()).hexdigest()[:10].upper()


def queue(state, key, message):
    if len(message)>3900:
        for i in range(0,len(message),3900):
            queue(state,f'{key}:part:{i//3900}',message[i:i+3900])
        return
    if key not in state['outbox']:
        state['outbox'][key] = {'text':message, 'status':'pending'}


def balance(state, mode):
    flows = state['accounts'][mode]
    if not flows:
        return None
    return sum(f['delta'] for f in flows) + sum(b.get('pnl', 0) for b in state['bets'].values() if b['mode'] == mode)


def metrics(state, mode, bets=None):
    rows = list(bets) if bets is not None else [b for b in state['bets'].values() if b['mode']==mode]
    done = sorted((b for b in rows if b.get('result')), key=lambda b:(b['settled_at'], b['id']))
    pnl = sum(b['pnl'] for b in done)
    turnover = sum(b['stake'] for b in done if b['result']!='nula')
    clvs = [b['odds']/b['closing']['odds']-1 for b in done if b.get('closing') and b.get('placed_at', '') < b['closing']['at']]
    running = peak = drawdown = 0
    events = [(f['at'], 0, f['delta']) for f in state['accounts'][mode]] + [(b['settled_at'], 1, b['pnl']) for b in done]
    for _, kind, amount in sorted(events):
        running += amount
        peak = peak+amount if kind==0 else max(peak, running)
        if peak > 0:
            drawdown = max(drawdown, (peak-running)/peak)
    streak = 0
    for b in reversed([b for b in done if b['result']!='nula']):
        sign = 1 if b['result']=='gano' else -1
        if streak and (streak>0)!=(sign>0):
            break
        streak += sign
    return {'settled':len(done), 'pnl_cop':pnl/100, 'roi':pnl/turnover if turnover else None,
            'yield':pnl/turnover if turnover else None, 'max_drawdown':drawdown, 'streak':streak,
            'clv':sum(clvs)/len(clvs) if clvs else None, 'clv_n':len(clvs),
            'balance_cop':None if balance(state,mode) is None else balance(state,mode)/100}


def summary(state, mode, bets=None):
    m = metrics(state,mode,bets)
    pct = lambda v:'N/D' if v is None else f'{v:.1%}'
    bank = 'N/D' if m['balance_cop'] is None else f'{m["balance_cop"]:,.0f} COP'
    return (f'Saldo: {bank}\nLiquidadas: {m["settled"]} · P/L: {m["pnl_cop"]:,.0f} COP\n'
            f'ROI: {pct(m["roi"])} · Yield: {pct(m["yield"])}\n'
            f'Drawdown máximo: {pct(m["max_drawdown"])} · Racha: {m["streak"]:+d}\nCLV: {pct(m["clv"])} ({m["clv_n"]})')


def settle_bet(state, ident, result, at, source):
    bet = state['bets'].get(ident)
    if not bet:
        raise ValueError('Apuesta no registrada')
    if bet.get('result'):
        if bet['result'] != result:
            raise ValueError('Resultado previo distinto; no se sobrescribió')
        return False
    bet['result'] = result
    bet['pnl'] = int((Decimal(bet['stake'])*(Decimal(str(bet['odds']))-1)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)) if result=='gano' else -bet['stake'] if result=='perdio' else 0
    bet['settled_at'], bet['settlement_source'] = aware(at).isoformat(), source
    return True


def command(state, message, mode, at):
    parts = message.split()
    if not parts:
        raise ValueError('Comando vacío')
    cmd = parts[0].split('@')[0].lower(); args = parts[1:]
    if cmd in {'/start','/help'}:
        return '/tomada ID cuota stake\n/omitida ID\n/resultado ID gano|perdio|nula\n/bankroll monto\n/resumen\n/pendientes'
    if cmd == '/bankroll' and len(args)==1:
        target = cents(args[0]); current = balance(state,mode)
        delta = target-(current or 0)
        state['accounts'][mode].append({'at':aware(at).isoformat(), 'delta':delta, 'target':target})
        return f'Bankroll {mode}: {target/100:,.0f} COP'
    if cmd == '/resumen' and not args:
        lines=[f'Modo: {mode}',summary(state,mode)]
        for dimension in ['sport','league','market']:
            rows=[b for b in state['bets'].values() if b['mode']==mode]
            for value in sorted({b[dimension] for b in rows}):
                m=metrics(state,mode,[b for b in rows if b[dimension]==value])
                roi='N/D' if m['roi'] is None else f'{m["roi"]:.1%}'
                clv='N/D' if m['clv'] is None else f'{m["clv"]:.1%}'
                lines.append(f'{value}: {m["settled"]} · P/L {m["pnl_cop"]:,.0f} COP · ROI {roi} · CLV {clv}')
        return '\n'.join(lines)
    if cmd == '/pendientes' and not args:
        pending = [b for b in state['bets'].values() if b['mode']==mode and not b.get('result')]
        return '\n'.join(f'{b["id"]}: {b["selection"]} · {b["stake"]/100:,.0f} COP @ {b["odds"]:.2f}' for b in pending) or 'No hay apuestas pendientes'
    if cmd == '/tomada' and len(args)==3:
        ident = args[0].upper(); pick = state['predictions'].get(ident)
        if not pick:
            raise ValueError('ID desconocido; usa un ID del reporte')
        odds = float(args[1]); stake = cents(args[2])
        if not math.isfinite(odds) or odds<=1 or stake<=0:
            raise ValueError('Cuota o stake inválidos')
        key = mode+':'+ident
        if key in state['bets']:
            old = state['bets'][key]
            if old['odds']!=odds or old['stake']!=stake:
                raise ValueError('ID ya registrado con otros importes')
            return f'{ident}: ya registrada'
        selection = (pick['home'],'Empate',pick['away'])[pick['outcome']]
        state['bets'][key] = {'id':key, 'prediction_id':ident, 'mode':mode, 'odds':odds, 'stake':stake,
                             'placed_at':aware(at).isoformat(), 'selection':selection, 'sport':'football',
                             'league':pick['league'], 'market':'1X2', 'result':None, 'pnl':0}
        return f'{ident}: tomada @ {odds:.2f} · {stake/100:,.0f} COP'
    if cmd == '/omitida' and len(args)==1:
        ident = args[0].upper()
        if ident not in state['predictions']:
            raise ValueError('ID desconocido')
        if mode+':'+ident in state['bets']:
            raise ValueError('Apuesta ya tomada; no se elimina con /omitida')
        state['predictions'][ident].setdefault('omitted_modes',[])
        if mode not in state['predictions'][ident]['omitted_modes']:
            state['predictions'][ident]['omitted_modes'].append(mode)
        return f'{ident}: omitida'
    if cmd == '/resultado' and len(args)==2 and args[1].lower() in {'gano','perdio','nula'}:
        ident = mode+':'+args[0].upper()
        settle_bet(state,ident,args[1].lower(),at,'usuario')
        return f'{args[0].upper()}: {args[1].lower()}\n'+summary(state,mode)
    raise ValueError('Formato inválido. Usa /help')


def process_updates(state, updates, chat, mode, at):
    for update in sorted(updates,key=lambda u:u['update_id']):
        number = int(update['update_id'])
        if number < state['offset']:
            continue
        msg = update.get('message',{})
        authorized = msg.get('chat',{}).get('type')=='private' and str(msg.get('chat',{}).get('id'))==str(chat) and str(msg.get('from',{}).get('id'))==str(chat)
        if authorized and isinstance(msg.get('text'),str) and msg['text'].startswith('/'):
            when = datetime.fromtimestamp(msg.get('date',aware(at).timestamp()),aware(at).tzinfo)
            try:
                reply = command(state,msg['text'],mode,when)
                state['audit'].append({'update_id':number, 'at':aware(at).isoformat(), 'command':msg['text'].split()[0], 'mode':mode})
            except (ValueError,KeyError,TypeError,OverflowError) as error:
                reply = str(error) if isinstance(error,ValueError) else 'No se pudo procesar el comando'
            queue(state,f'update:{number}',reply)
        state['offset'] = number+1


def export_state(state, directory):
    directory = Path(directory); directory.mkdir(parents=True,exist_ok=True)
    (directory/'tracking.json').write_text(json.dumps(state,ensure_ascii=False,indent=2,sort_keys=True),encoding='utf-8')
    columns = ['id','prediction_id','mode','sport','league','market','selection','placed_at','odds','stake_cop','result','pnl_cop','settled_at','closing_odds','closing_at','clv']
    with (directory/'bets.csv').open('w',newline='',encoding='utf-8') as output:
        writer = csv.DictWriter(output,fieldnames=columns); writer.writeheader()
        for b in sorted(state['bets'].values(),key=lambda b:b['id']):
            row = {k:b.get(k) for k in columns}; close=b.get('closing')
            row.update(stake_cop=b['stake']/100,pnl_cop=b.get('pnl',0)/100,closing_odds=close['odds'] if close else None,
                       closing_at=close['at'] if close else None,clv=b['odds']/close['odds']-1 if close and b['placed_at']<close['at'] else None)
            writer.writerow(row)
    # Rebuilt deterministically from the auditable canonical state.
    with sqlite3.connect(directory/'tracking.sqlite3') as db:
        for name, rows in [('bets',state['bets']),('predictions',state['predictions']),('outbox',state['outbox'])]:
            db.execute(f'CREATE TABLE IF NOT EXISTS {name} (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            db.execute(f'DELETE FROM {name}')
            db.executemany(f'INSERT INTO {name} VALUES (?,?)',[(key,json.dumps(value,ensure_ascii=False,sort_keys=True)) for key,value in sorted(rows.items())])
        db.execute('CREATE TABLE IF NOT EXISTS metadata (id TEXT PRIMARY KEY,payload TEXT NOT NULL)')
        db.execute('DELETE FROM metadata')
        db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(state[k],sort_keys=True)) for k in ['schema','offset','accounts','audit','calibration','disabled']])
