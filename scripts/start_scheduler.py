"""Start exactly one local scheduler. Run from any directory with venv Python."""
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import time

root=Path(__file__).resolve().parents[1]
from dotenv import load_dotenv
load_dotenv(root/'.env',override=False)
if os.environ.get('SPORTSVALUE_LOCAL_SCHEDULER','1')=='0':
    print('Local scheduler disabled: GitHub-only mode');sys.exit(0)
runtime=root/'data/runtime'; runtime.mkdir(parents=True,exist_ok=True)
with (runtime/'launcher.lock').open('a') as launcher:
    fcntl.flock(launcher,fcntl.LOCK_EX)
    with (runtime/'scheduler.lock').open('a') as service_lock:
        try:fcntl.flock(service_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print('Scheduler already active');sys.exit(0)
        fcntl.flock(service_lock,fcntl.LOCK_UN)
    with (runtime/'scheduler.log').open('ab') as log:
        process=subprocess.Popen([sys.executable,'-m','sportsvalue','daemon','--root',str(root),'--deliver'],
                                 cwd=root,stdout=log,stderr=log,start_new_session=True,stdin=subprocess.DEVNULL)
    time.sleep(.5)
    if process.poll() is not None:
        raise SystemExit('Scheduler failed to start; inspect data/runtime/scheduler.log')
    print(f'Scheduler started: PID {process.pid}; 08:00 America/Bogota')
