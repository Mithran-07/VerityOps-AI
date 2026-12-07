"""Local configuration and volatile operator sessions. No credential logging."""
from dataclasses import dataclass,field
from datetime import datetime,timezone,timedelta
from urllib.parse import urlsplit
import secrets
import time
import hmac
import hashlib
from .errors import CoreError
from .schemas import canonical

@dataclass(frozen=True)
class OperatorSettings:
    bootstrap_secret: str = field(repr=False)
    origin: str = 'http://127.0.0.1:8000'

    def __post_init__(self):
        try:
            raw=bytes.fromhex(self.bootstrap_secret)
            url=urlsplit(self.origin)
            if len(raw)!=32 or len(self.bootstrap_secret)!=64 or url.hostname!='127.0.0.1' or url.scheme not in ('http','https') or url.path or url.query or url.fragment or url.username or url.password:
                raise ValueError()
            _=url.port
        except (ValueError,TypeError):raise CoreError('INVALID_OPERATOR_CONFIGURATION') from None

class Sessions:
    def __init__(self,settings):
        self.settings=settings
        self._sessions={}

    def login(self,secret):
        if not hmac.compare_digest(secret.encode(),self.settings.bootstrap_secret.encode()):
            raise CoreError('UNAUTHENTICATED')
        token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32)
        self._sessions[token]=(csrf,time.monotonic()+28800)
        return token,{'operator_id':'local-operator','csrf_token':csrf,'expires_at':(datetime.now(timezone.utc)+timedelta(hours=8)).isoformat(timespec='milliseconds').replace('+00:00','Z')}

    def check(self,token,csrf=None,mutation=False):
        record=self._sessions.get(token)
        if not record or time.monotonic()>=record[1]:
            self._sessions.pop(token,None)
            raise CoreError('UNAUTHENTICATED')
        if mutation and (not csrf or not hmac.compare_digest(csrf.encode(),record[0].encode())):
            raise CoreError('CSRF_REJECTED')

    def logout(self,token):self._sessions.pop(token,None)
    def clear(self):self._sessions.clear()

    def contains_credentials(self,text):
        known=[self.settings.bootstrap_secret,*self._sessions.keys(),*(x[0] for x in self._sessions.values())]
        return any(value and value in text for value in known)

    def fingerprint(self,method,path,body):
        return hmac.new(bytes.fromhex(self.settings.bootstrap_secret),canonical({'purpose':'api-idempotency-v1','method':method,'path':path,'body':body}).encode(),hashlib.sha256).hexdigest()
