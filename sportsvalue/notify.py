"""Telegram delivery using environment bindings. Never log token-bearing URLs."""
import json
import os
from urllib.request import Request,urlopen


def send_telegram(report):
    token=os.environ.get('TELEGRAM_BOT_TOKEN')
    chat=os.environ.get('TELEGRAM_CHAT_ID')
    if not token or not chat:
        raise ValueError('Configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID securely')
    # Telegram accepts document captions; a .md attachment preserves the full report.
    import secrets
    boundary='sportsvalue-'+secrets.token_hex(16)
    data=(f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat}\r\n'
          f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\nReporte diario paper — ninguna apuesta está garantizada.\r\n'
          f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="reporte.md"\r\nContent-Type: text/markdown; charset=utf-8\r\n\r\n{report}\r\n--{boundary}--\r\n').encode()
    try:
        req=Request(f'https://api.telegram.org/bot{token}/sendDocument',data=data,
                    headers={'Content-Type':f'multipart/form-data; boundary={boundary}'})
        with urlopen(req,timeout=30) as response:
            result=json.load(response)
        if result.get('ok') is not True:
            raise RuntimeError('Telegram rejected the document')
    except Exception:
        raise RuntimeError('Telegram delivery failed; check secure bindings and connectivity') from None
    return result['result']['message_id']
