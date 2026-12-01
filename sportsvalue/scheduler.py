"""Local 08:00 Colombia scheduler. Cloud must remain powered on."""
from datetime import timedelta
import fcntl
import logging
from pathlib import Path
import time
from .ledger import aware,now
from .daily import run_daily

log=logging.getLogger(__name__)


def next_run(at,completed_today):
    at=aware(at)
    target=at.replace(hour=8,minute=0,second=0,microsecond=0)
    if at>=target and not completed_today:return at # Startup catch-up, once.
    if at>=target:return target+timedelta(days=1)
    return target


def serve(root='.',deliver=False):
    import os
    if os.environ.get('SPORTSVALUE_LOCAL_SCHEDULER','0')!='1':
        raise ValueError('Local scheduler disabled: GitHub-only mode')
    root=Path(root).resolve(); runtime=root/'data/runtime'; runtime.mkdir(parents=True,exist_ok=True)
    with (runtime/'scheduler.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('Scheduler already running') from None
        (runtime/'scheduler.pid').write_text(str(__import__('os').getpid()))
        log.info('Scheduler active: 08:00 America/Bogota; requires running Cloud instance')
        retry_after=None
        while True:
            at=now(); completed=(runtime/f'run-{at.date().isoformat()}.json').exists()
            target=next_run(at,completed)
            if at>=target and (retry_after is None or at>=retry_after):
                try:
                    run_daily(root,at,deliver)
                    retry_after=None
                except Exception as error:
                    # Do not log exception details: a source may include request credentials.
                    log.error('Daily run failed (%s); retry in 10 minutes',type(error).__name__)
                    retry_after=at+timedelta(minutes=10)
            time.sleep(min(30,max(1,(target-at).total_seconds())))
