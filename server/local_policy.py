"""Local preview controls, not authentication or public-hosting security."""
from __future__ import annotations
import os
import re
import secrets
from threading import RLock
from urllib.parse import urlsplit
from fastapi import Request
from fastapi.responses import JSONResponse

# Browser-facing Host validation mitigates DNS rebinding. It is not a network
# ACL: a non-browser process can forge Host. Bind to loopback as well.
_LOCAL_HOST = re.compile(r'(?:127\.0\.0\.1|localhost|\[::1\])(?::([0-9]{1,5}))?', re.I)


def provider_enabled() -> bool:
    return os.environ.get('MOONLIT_ENABLE_PROVIDER_READS') == '1'


class WorkbenchProviderAuthorization:
    """One local Workbench process, never an agent/SDK permission.

    The token protects the explicit browser POST against cross-origin requests.
    Local processes with direct server access remain within the local trust
    boundary. Neither permission nor token is persisted. Restart resets both.
    """
    def __init__(self) -> None:
        self._lock=RLock()
        self._granted=False
        self._token=secrets.token_urlsafe(32)

    def source(self)->str:
        with self._lock:
            if provider_enabled():return "environment"
            return "workbench" if self._granted else "none"

    def csrf_token(self)->str|None:
        with self._lock:
            return self._token if self.source()=="none" else None

    def grant(self,token:str,acknowledged:bool)->bool:
        with self._lock:
            if acknowledged is not True or self.source()!="none":return False
            if not isinstance(token,str) or not token.isascii() or not secrets.compare_digest(token,self._token):return False
            self._granted=True
            self._token=""  # single use; authorization does not trigger a read
            return True


def strict_workbench_origin(request:Request,*,required:bool)->bool:
    """Mutation requires explicit same-origin, not the dev-origin exception."""
    hosts=request.headers.getlist("host")
    if len(hosts)!=1 or not local_authority(hosts[0]):return False
    sites=request.headers.getlist("sec-fetch-site")
    if len(sites)>1 or (sites and sites[0].lower() not in ("same-origin","none")):return False
    origins=request.headers.getlist("origin")
    if not origins:return not required
    expected=f"{request.url.scheme}://{hosts[0].lower()}"
    return len(origins)==1 and origins[0]==expected


def research_history_enabled() -> bool:
    return os.environ.get("MOONLIT_ENABLE_RESEARCH_HISTORY") == "1"


def local_authority(value: str) -> bool:
    m=_LOCAL_HOST.fullmatch(value)
    return m is not None and (m.group(1) is None or 1<=int(m.group(1))<=65535)


def real_security_symbol(value:str)->bool:
    """Provider-facing requests never use reserved fictional or path symbols."""
    return isinstance(value,str) and bool(re.fullmatch(r"[A-Za-z0-9^=.-]{1,20}",value)) and value not in (".","..") and not value.upper().startswith("DEMO-")


def local_request_failure(request: Request) -> JSONResponse|None:
    host=request.headers.get('host','')
    if not local_authority(host):
        return JSONResponse({'detail':'Moonlit local preview requires a loopback Host.'},status_code=403)
    if request.url.path.startswith('/api/') or request.url.path=='/openapi.json':
        origin=request.headers.get('origin')
        # Allow same-origin and the documented local development frontend.
        if origin is not None:
            try:
                u=urlsplit(origin)
                allowed=u.scheme in ('http','https') and not (u.path or u.query or u.fragment or u.username or u.password) and local_authority(u.netloc) and (u.netloc.lower()==host.lower() or u.port==5173)
            except ValueError:allowed=False
            if not allowed:return JSONResponse({'detail':'Cross-origin local API access denied.'},status_code=403)
        elif request.headers.get('sec-fetch-site','').lower()=='cross-site':
            return JSONResponse({'detail':'Cross-site local API access denied.'},status_code=403)
    return None


def app_provider_route(path: str,method: str) -> bool:
    if path.startswith('/api/research/'):
        return re.fullmatch(r'/api/research/[^/]+/(?:progress|history)',path) is None
    return path=='/api/moonlit/search' or (path=='/api/moonlit/watchlist/refresh' and method=='POST')


def blocked_provider() -> JSONResponse:
    return JSONResponse({'detail':'Offline preview. An operator must enable MOONLIT_ENABLE_PROVIDER_READS=1 and confirm lawful provider access before live reads.'},status_code=403)
