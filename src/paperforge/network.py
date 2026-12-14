"""Bounded public HTTP downloads; never fetch private/local addresses."""
import ipaddress
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from .io import Blocked

MAX_BYTES = 80 * 1024 * 1024

def public_url(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password:
        raise Blocked("Only public HTTP(S) URLs without embedded credentials are allowed")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except OSError as exc:
        raise Blocked(f"DNS resolution failed for {parsed.hostname}") from exc
    if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):
        raise Blocked("Private or non-global download destination rejected")
    return url

class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            old_host = (urllib.parse.urlsplit(req.full_url).hostname or "").lower()
            new_host = (urllib.parse.urlsplit(newurl).hostname or "").lower()
            if old_host != new_host:
                for hdr_dict in (new_req.headers, new_req.unredirected_hdrs):
                    for k in list(hdr_dict.keys()):
                        if k.lower() in {"authorization", "x-api-key", "api-key"}:
                            del hdr_dict[k]
        return new_req

def fetch(url, headers=None, limit=MAX_BYTES):
    public_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": "PaperForge/0.1 research-client", **(headers or {})})
    for attempt in range(3):
        try:
            with urllib.request.build_opener(Redirect()).open(request, timeout=45) as response:
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise Blocked("Download exceeded configured byte limit")
                return data
        except urllib.error.HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 2:
                raise Blocked(f"HTTP {exc.code} from {urllib.parse.urlsplit(url).hostname}") from exc
            delay = min(10, 2 ** attempt)
            if exc.code == 429 and exc.headers:
                ra = exc.headers.get("Retry-After")
                if ra and ra.strip().isdigit():
                    delay = min(60, max(1, int(ra.strip())))
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 2:
                raise Blocked(f"Network request failed for {urllib.parse.urlsplit(url).hostname}") from exc
            time.sleep(2 ** attempt)
