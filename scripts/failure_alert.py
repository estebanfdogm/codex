"""Dependency-free failure alert; does not require a valid config.yaml."""
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen


def main():
    token=os.environ.get('TELEGRAM_BOT_TOKEN');chat=os.environ.get('TELEGRAM_CHAT_ID')
    if not token or not chat:
        raise RuntimeError('Telegram no configurado para alertas')
    failure=Path('runtime/failure.txt')
    cause=failure.read_text(encoding='utf-8') if failure.is_file() else os.environ.get('BOT_FAILURE_STAGE','workflow')
    message='Fallo del bot: '+cause+'. '+os.environ.get('RUN_URL','')
    body=urlencode({'chat_id':chat,'text':message,'disable_web_page_preview':'true'}).encode()
    for attempt in range(3):
        try:
            with urlopen(Request(f'https://api.telegram.org/bot{token}/sendMessage',data=body),timeout=30) as response:
                if json.load(response).get('ok') is not True:
                    raise RuntimeError('Alerta no confirmada')
            print('Alerta de fallo enviada')
            return
        except HTTPError as error:
            if error.code==429 and attempt<2:
                time.sleep(min(30,2**(attempt+1)));continue
            raise RuntimeError('Telegram no confirmó la alerta') from None
        except Exception:
            # No retry on ambiguous sends; avoid duplicate alerts after timeouts.
            raise RuntimeError('Entrega de alerta sin confirmar') from None


if __name__=='__main__':
    try:main()
    except Exception as error:raise SystemExit(type(error).__name__+': alerta no entregada') from None
