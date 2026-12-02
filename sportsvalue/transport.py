"""Bounded retries, safe provider errors and persistent GET caches."""
import hashlib
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        from urllib.parse import urlparse
        target=super().redirect_request(req,fp,code,msg,headers,newurl)
        if target is not None and urlparse(req.full_url).netloc!=urlparse(newurl).netloc:
            target.remove_header('Authorization');target.remove_header('X-api-key')
        return target


class ProviderError(RuntimeError):
    def __init__(self, provider, status='red', uncertain=False):
        self.provider, self.status, self.uncertain = provider, str(status), uncertain
        super().__init__(f'{provider}: {self.status}')


class HTTP:
    def __init__(self, state, config, clock=time.time, sleep=time.sleep, opener=None):
        self.state, self.config, self.clock, self.sleep, self.opener = state, config, clock, sleep, opener or build_opener(SafeRedirect()).open
        self.sports=set()

    def request(self, url, provider, fields=None, headers=None, ttl=0, raw=False, idempotent=False):
        # URL never contains secrets; odds auth is sent in a header.
        key = hashlib.sha256(url.encode()).hexdigest()
        cached = self.state.setdefault('cache', {}).get(key)
        if fields is None and cached and self.clock()-cached['at'] < ttl:
            body = cached['body'].encode('utf-8')
            return body if raw else json.loads(body)
        if provider == 'Odds API':
            usage = self.state.setdefault('quota', {})
            day = __import__('datetime').datetime.fromtimestamp(self.clock(), __import__('zoneinfo').ZoneInfo('America/Bogota')).date().isoformat()
            month=day[:7]
            usage.setdefault('month',month)
            if usage['month']!=month:
                usage.update(month=month,used_month=0)
                usage.pop('remaining',None)
            if usage.get('day') != day:
                usage.update(day=day, used_today=0)
            import calendar
            days_left=calendar.monthrange(int(day[:4]),int(day[5:7]))[1]-int(day[8:])+1
            remaining=min(usage.get('remaining',self.config.get('api_monthly_budget',500)),self.config.get('api_monthly_budget',500)-usage.get('used_month',0))
            daily=min(self.config['api_daily_budget'],max(0,(remaining+usage.get('used_today',0)-self.config['api_reserve'])//days_left))
            estimated=2
            if remaining-estimated<self.config['api_reserve'] or usage.get('used_today',0)+estimated>daily:
                raise ProviderError(provider, 'cuota reservada')
        data = None if fields is None else urlencode(fields).encode()
        attempts = int(self.config.get('http_attempts', 4))
        for attempt in range(attempts):
            try:
                req = Request(url, data=data, headers=headers or {})
                with self.opener(req, timeout=45) as response:
                    body = response.read()
                    if provider == 'Odds API':
                        usage = self.state['quota']
                        cost=int(response.headers.get('x-requests-last', 1))
                        usage['used_today'] = usage.get('used_today', 0) + cost
                        usage['used_month'] = usage.get('used_month', 0) + cost
                        if response.headers.get('x-requests-remaining'):
                            usage['remaining'] = int(response.headers['x-requests-remaining'])
                parsed = body if raw else json.loads(body)
                if fields is None and ttl:
                    self.state['cache'][key] = {'at': self.clock(), 'body': body.decode('utf-8-sig')}
                    # Cache payloads are public provider data, never credentials.
                return parsed
            except HTTPError as error:
                retry = error.code == 429 or error.code >= 500
                # A POST with a server error may already have been accepted.
                if fields is not None and not idempotent and error.code != 429:
                    raise ProviderError(provider, error.code, error.code >= 500) from None
                if not retry or attempt == attempts-1:
                    raise ProviderError(provider, error.code) from None
                self.sleep(min(30, max(2**attempt, int(error.headers.get('Retry-After', 0)))))
            except (URLError, TimeoutError, OSError):
                if fields is not None and not idempotent:
                    raise ProviderError(provider, 'entrega sin confirmar', True) from None
                if attempt == attempts-1:
                    raise ProviderError(provider) from None
                self.sleep(min(16, 2**attempt))
            except (ValueError, KeyError, TypeError):
                raise ProviderError(provider, 'respuesta inválida') from None

    def odds(self, sport, endpoint='odds', ttl=300):
        if sport not in self.sports and len(self.sports)>=self.config.get('api_max_leagues_per_execution',2):
            raise ProviderError('Odds API','límite de ligas por ejecución')
        self.sports.add(sport)
        key = os.environ.get('ODDS_API_KEY')
        if not key:
            raise ProviderError('Odds API', 'clave pendiente')
        query = {'regions':'eu,uk', 'markets':'h2h', 'oddsFormat':'decimal'} if endpoint == 'odds' else {'daysFrom':3, 'dateFormat':'iso'}
        return self.request(f'https://api.the-odds-api.com/v4/sports/{sport}/{endpoint}/?'+urlencode(query), 'Odds API', headers={'x-api-key':key}, ttl=ttl)


class Telegram:
    def __init__(self, http, token, chat):
        if not token or not chat:
            raise ProviderError('Telegram', 'configuración pendiente')
        self.http, self.base, self.chat = http, f'https://api.telegram.org/bot{token}/', str(chat)

    def call(self, method, fields):
        # Only POST, no URL/key logging or caching.
        result = self.http.request(self.base+method, 'Telegram', fields=fields, idempotent=method=='getUpdates')
        if result.get('ok') is not True:
            raise ProviderError('Telegram', 'solicitud rechazada')
        return result['result']

    def updates(self, offset):
        return self.call('getUpdates', {'offset':offset, 'timeout':0, 'limit':100, 'allowed_updates':json.dumps(['message'])})

    def send(self, message):
        return self.call('sendMessage', {'chat_id':self.chat, 'text':message, 'disable_web_page_preview':'true'})['message_id']
