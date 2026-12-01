"""Read private chat IDs from bot updates; never send a message or print the token."""
import json
import os
from urllib.request import urlopen
from dotenv import load_dotenv

load_dotenv(override=False)
token=os.environ.get('TELEGRAM_BOT_TOKEN')
if not token:raise SystemExit('Configure TELEGRAM_BOT_TOKEN securely first.')
try:
    with urlopen(f'https://api.telegram.org/bot{token}/getUpdates',timeout=30) as r:
        data=json.load(r)
    if data.get('ok') is not True:raise ValueError('Request rejected')
    chats={m['message']['chat']['id'] for m in data.get('result',[])
           if m.get('message',{}).get('chat',{}).get('type')=='private'}
except Exception:
    raise SystemExit('Cannot read Telegram updates; check token and access. Credential omitted.') from None
if not chats:raise SystemExit('Send /start to your bot in Telegram, then rerun this script.')
if len(chats)>1:raise SystemExit('Multiple private chats found; select your chat ID securely from Telegram configuration.')
print('TELEGRAM_CHAT_ID='+str(chats.pop()))
