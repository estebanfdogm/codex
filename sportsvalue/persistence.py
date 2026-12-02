"""Fast-forward-only state commits; no confirmation or send before persistence."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from .tracker import export_state


class StateConflict(RuntimeError):
    pass


class GitStore:
    def __init__(self, source='.', directory=None):
        self.source=Path(source).resolve()
        self.directory=Path(directory or tempfile.mkdtemp(prefix='sportsvalue-state-'))
        self.git(['fetch','origin','data'],self.source)
        self.git(['worktree','add','--detach',str(self.directory),'FETCH_HEAD'],self.source)
        self.path=self.directory/'tracking'
        statefile=self.path/'tracking.json'
        if not statefile.is_file():
            raise StateConflict('Falta el estado original de la rama data')
        self.state=json.loads(statefile.read_text(encoding='utf-8'))
        if self.state.get('schema')!=1:
            raise StateConflict('Versión de estado no admitida')
        self.git(['config','user.name','github-actions[bot]'])
        self.git(['config','user.email','41898282+github-actions[bot]@users.noreply.github.com'])

    def git(self,args,cwd=None):
        result=subprocess.run(['git',*args],cwd=cwd or self.directory,capture_output=True,text=True)
        if result.returncode:
            raise StateConflict('Persistencia Git: '+args[0])
        return result.stdout.strip()

    def save(self,message='Update Telegram tracking state',extra_paths=()):
        export_state(self.state,self.path)
        self.git(['add','tracking/'])
        for path in extra_paths:
            if path!='research/':raise StateConflict('Ruta adicional no permitida')
            self.git(['add',path])
        changed=subprocess.run(['git','diff','--cached','--quiet'],cwd=self.directory).returncode
        if changed==0:return
        if changed!=1:raise StateConflict('No se pudo comparar el estado')
        self.git(['commit','-m',message])
        # No force: another writer advancing data makes this push fail before sends.
        try:self.git(['push','origin','HEAD:refs/heads/data'])
        except StateConflict:
            raise StateConflict('Conflicto o permiso al guardar data; comandos sin confirmar') from None


def flush_outbox(store,telegram):
    from .transport import ProviderError
    for key,item in store.state['outbox'].items():
        if item['status'] not in {'pending','retryable'}:continue
        item['status']='sending'
        store.save('Reserve Telegram delivery '+key)
        try:
            item['message_id']=telegram.send(item['text'])
            item['status']='sent'
        except ProviderError as error:
            item['status']='uncertain' if error.uncertain else 'retryable'
            store.save('Record Telegram delivery outcome '+key)
            raise
        store.save('Confirm Telegram delivery '+key)
