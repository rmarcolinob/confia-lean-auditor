"""Mobile-only hashed, revocable sessions. Web session files are never written."""
import hashlib
import hmac
import secrets
import time
from fastapi import HTTPException
from .store import AuthStore, SESSION_SECONDS

def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

class MobileSessionStore(AuthStore):
    def issue(self, user_id):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        now = int(time.time())
        with self._locked():
            data = {k:v for k,v in self._read('sessions.json').items() if v['expires_at'] > now}
            if len(data) >= 4096:
                raise HTTPException(503, 'Limite de sessões móveis atingido.')
            data[digest(token)] = {'user_id':user_id, 'created_at':now,
                                  'expires_at':now + SESSION_SECONDS, 'csrf_hash':digest(csrf)}
            self._write('sessions.json', data)
        return {'token':token, 'csrf':csrf, 'expires_at':now + SESSION_SECONDS}

    def lookup(self, token):
        if not token or len(token) != 43: return None
        with self._locked(): record = self._read('sessions.json').get(digest(token))
        now = int(time.time())
        if not record or record['expires_at'] <= now or record['expires_at'] > record['created_at'] + SESSION_SECONDS:
            return None
        return record

    def valid_csrf(self, record, csrf):
        return bool(csrf and len(csrf) == 43 and hmac.compare_digest(record['csrf_hash'], digest(csrf)))

    def revoke(self, token):
        with self._locked():
            data = self._read('sessions.json'); data.pop(digest(token), None)
            self._write('sessions.json', data)

    def login_attempt(self, login, peer):
        # This base has no shared login limiter. Reuse password verification and
        # add the approved mobile-only persisted 5/minute limiter, never XFF.
        now = time.time()
        keys = [digest('login:' + login.casefold()), digest('peer:' + peer)]
        with self._locked():
            data = {k:[t for t in times if now - 60 < t <= now]
                    for k,times in self._read('attempts.json').items()}
            data = {k:v for k,v in data.items() if v}
            if any(len(data.get(k, [])) >= 5 for k in keys) or len(data) > 4096:
                raise HTTPException(429, 'Muitas tentativas. Aguarde um minuto.', headers={'Retry-After':'60'})
            for k in keys: data.setdefault(k, []).append(now)
            self._write('attempts.json', data)
