"""Explicit manual journal commands; no account access or bet placement."""
import json
from .ledger import Ledger


def add_commands(sub):
    p=sub.add_parser('journal',help='Paper/manual journal; no account access')
    p.add_argument('--directory',default='data/journal')
    commands=p.add_subparsers(dest='operation',required=True)
    init=commands.add_parser('init'); init.add_argument('--bankroll',type=float,required=True)
    status=commands.add_parser('status'); status.add_argument('--mode',choices=['paper','manual'],default='paper')
    add=commands.add_parser('record')
    add.add_argument('--id',required=True); add.add_argument('--event',required=True)
    add.add_argument('--market',required=True); add.add_argument('--odds',type=float,required=True)
    add.add_argument('--stake',type=float,required=True)
    add.add_argument('--mode',choices=['paper','manual'],default='paper')
    settle=commands.add_parser('settle'); settle.add_argument('--id',required=True)
    settle.add_argument('--result',choices=['win','loss','void'],required=True)
    settle.add_argument('--closing',type=float)
    commands.add_parser('export')


def run(args):
    b=Ledger(args.directory)
    if args.operation != 'init':
        with b.connect() as c:
            if not c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='config'").fetchone():
                raise ValueError('Initialize journal first: journal init --bankroll AMOUNT')
    if args.operation=='init':b.initialize(args.bankroll)
    elif args.operation=='record':b.record(args.id,[args.event],args.market,args.odds,args.stake,mode=args.mode)
    elif args.operation=='settle':b.settle(args.id,args.result,args.closing)
    elif args.operation=='export':b.export()
    print(json.dumps(b.status(mode=getattr(args,'mode','paper')),ensure_ascii=False,indent=2))
