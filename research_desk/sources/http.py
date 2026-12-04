"""Small HTTP helper with retries and a browser-like User-Agent (NSE rejects the default)."""

from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

import certifi

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 ResearchDesk/0.1"


class NotFound(Exception):
    pass


class FetchError(Exception):
    pass


def request(url: str, headers: Optional[Dict[str, str]] = None, data: Optional[bytes] = None,
            method: Optional[str] = None, retries: int = 3, timeout: int = 30) -> bytes:
    context = ssl.create_default_context(cafile=certifi.where())
    last = "unknown error"
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"User-Agent": USER_AGENT, "Accept": "*/*", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=context) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise NotFound(url)
            last = "HTTP %d" % error.code
            if error.code < 500 and error.code != 429:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last = str(getattr(error, "reason", error))
        if attempt < retries - 1:
            time.sleep(2 ** attempt)
    # The query string is left out because some APIs carry keys there.
    raise FetchError("%s: %s" % (url.split("?")[0], last))


def get_text(url: str, **kwargs: Any) -> str:
    return request(url, **kwargs).decode("utf-8-sig", errors="replace")


def get_json(url: str, **kwargs: Any) -> Any:
    return json.loads(get_text(url, **kwargs))
