"""Verify credentials in Actions without creating a journal or exposing secrets."""
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def request(url, fields=None):
    try:
        data = None if fields is None else urlencode(fields).encode()
        with urlopen(Request(url, data=data), timeout=30) as response:
            return json.load(response)
    except Exception:
        raise RuntimeError('Provider request failed; check secure secrets, access and connectivity.') from None


def select_chat(updates, username):
    username = username.strip().lstrip('@').casefold()
    if not username:
        raise RuntimeError('Enter your own Telegram username in the workflow input.')
    chats = {}
    for update in updates:
        message = update.get('message', {})
        chat = message.get('chat', {})
        if chat.get('type') == 'private':
            chats.setdefault(chat['id'], []).append(message)
    if len(chats) != 1:
        raise RuntimeError('Expected exactly one private recipient. No recipient selected. Send /start, or review multiple recipients explicitly.')
    chat_id, messages = next(iter(chats.items()))
    if not any(m.get('from', {}).get('id') == chat_id
               and m.get('from', {}).get('username', '').casefold() == username
               and m.get('text', '').split(maxsplit=1)[0:1] == ['/start']
               for m in messages):
        raise RuntimeError('No /start from the exact expected private username. No message sent.')
    return str(chat_id)


def main():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise RuntimeError('Run provider verification exclusively in GitHub Actions.')
    token = os.environ.get('TELEGRAM_BOT_TOKEN')
    key = os.environ.get('ODDS_API_KEY')
    if not token:
        raise RuntimeError('Configure TELEGRAM_BOT_TOKEN in repository secrets.')
    base = f'https://api.telegram.org/bot{token}/'
    bot = request(base + 'getMe')
    if bot.get('ok') is not True or bot['result'].get('is_bot') is not True:
        raise RuntimeError('Bot identity could not be verified.')
    print('Verified bot: @' + bot['result']['username'])
    updates = request(base + 'getUpdates', {'allowed_updates': json.dumps(['message'])})
    if updates.get('ok') is not True:
        raise RuntimeError('Cannot verify /start updates.')
    chat_id = select_chat(updates.get('result', []), os.environ.get('EXPECTED_TELEGRAM_USERNAME', ''))
    print(f'::add-mask::{chat_id}')
    configured = os.environ.get('TELEGRAM_CHAT_ID')
    if configured and configured != chat_id:
        raise RuntimeError('Configured TELEGRAM_CHAT_ID differs from the verified /start recipient. No message sent.')
    chat = request(base + 'getChat', {'chat_id': chat_id})
    if chat.get('ok') is not True or chat['result'].get('type') != 'private' or str(chat['result']['id']) != chat_id:
        raise RuntimeError('Private chat identity could not be verified.')
    if os.environ.get('VERIFY_ODDS', '1') == '1':
        if not key:
            raise RuntimeError('Configure ODDS_API_KEY in repository secrets.')
        sports = request('https://api.the-odds-api.com/v4/sports/?' + urlencode({'apiKey': key}))
        if not isinstance(sports, list):
            raise RuntimeError('Odds API credential not verified.')
        print('Odds API authentication verified; no sport enabled.')
    else:
        print('Telegram-only verification: Odds API not checked.')
    text = ('Verificación de Sportsvalue. Tu chat_id es ' + chat_id +
            '. Guárdalo directamente en GitHub como TELEGRAM_CHAT_ID; no es tu teléfono. '
            'Este mensaje solo verifica configuración; el diario paper no se ha modificado.')
    sent = request(base + 'sendMessage', {'chat_id': chat_id, 'text': text})
    if sent.get('ok') is not True or str(sent['result']['chat']['id']) != chat_id:
        raise RuntimeError('Verification message delivery not confirmed.')
    print('Private recipient and Telegram delivery verified. Chat ID sent only to that chat.')
    print('TELEGRAM_CHAT_ID ' + ('matches.' if configured else 'must now be saved from the Telegram message into GitHub secrets.'))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        safe = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        raise SystemExit(safe) from None
