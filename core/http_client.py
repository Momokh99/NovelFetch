"""Shared httpx.AsyncClient factory with Android SSL workarounds.

On Android, Python's ssl module cannot reach the system certificate store,
so httpx (which uses certifi or the default SSL context) fails TLS
handshakes.  This module detects Android at import time and builds an
AsyncClient that disables certificate verification there, while keeping it
enabled on every other platform.

Every module that needs an HTTP client should call ``get_client()`` (or
``get_client_with_headers()`` for per-source custom headers) instead of
creating its own ``httpx.AsyncClient``.

This module also owns the helpers every source shares: HTML parsing
(``parse_html``/``fetch_soup``), browser-impersonated transport fallback
(``fetch_text``), and user-facing error wording (``describe_error``).
"""

from __future__ import annotations

import asyncio
import ssl
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol, TypeVar, cast

import httpx
from bs4 import BeautifulSoup


def _is_android() -> bool:
    try:
        from kivy.utils import platform  # pyright: ignore[reportMissingImports]

        return bool(platform == "android")
    except Exception:
        return False


_ANDROID = _is_android()

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}


def _make_ssl_context() -> ssl.SSLContext | None:
    """Return an SSL context suitable for the current platform.

    On Android the system CA bundle is not reachable from Python, so we
    create a permissive context that skips certificate verification.
    On desktop platforms we return None so httpx uses its own default
    (which verifies certificates via certifi).
    """
    if not _ANDROID:
        return None
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


_ssl_ctx: ssl.SSLContext | None = _make_ssl_context()


def get_client(
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    follow_redirects: bool = True,
) -> httpx.AsyncClient:
    """Create an ``httpx.AsyncClient`` with Android-aware SSL settings.

    Parameters
    ----------
    headers:
        Extra headers merged on top of the sensible defaults.
    timeout:
        Request timeout in seconds.
    follow_redirects:
        Whether to follow HTTP redirects.
    """
    merged = dict(_DEFAULT_HEADERS)
    if headers:
        merged.update(headers)
    return httpx.AsyncClient(
        headers=merged,
        follow_redirects=follow_redirects,
        timeout=timeout,
        # On Android the system CA store is unreachable; disable
        # verification so TLS handshakes succeed.  On desktop the
        # ssl_ctx is None and httpx verifies via certifi as usual.
        verify=_ssl_ctx if _ssl_ctx is not None else True,
    )


def get_client_with_headers(
    headers: dict[str, str],
    *,
    timeout: int = 30,
    follow_redirects: bool = True,
) -> httpx.AsyncClient:
    """Convenience wrapper for sources that supply their own headers.

    The provided *headers* override the defaults (e.g. a custom Referer).
    """
    return get_client(
        headers=headers, timeout=timeout, follow_redirects=follow_redirects
    )


# --------------------------------------------------------------------------
# HTML parsing
# --------------------------------------------------------------------------


def _detect_parser() -> str:
    """Return the fastest bs4 tree builder available on this machine.

    lxml parses roughly 1.6x faster than the pure-Python html.parser and
    releases the GIL while doing so, but it is a compiled extension that the
    Android APK does not bundle (see buildozer.spec).  Probe bs4 itself
    rather than ``import lxml`` so a broken native library also falls back
    instead of crashing on the first fetch.
    """
    for name in ("lxml", "html.parser"):
        try:
            BeautifulSoup("", name)
        except Exception:
            continue
        return name
    return "html.parser"


HTML_PARSER: str = _detect_parser()


async def parse_html(markup: str) -> BeautifulSoup:
    """Parse HTML off the event loop and return a ``BeautifulSoup``."""
    return await asyncio.to_thread(BeautifulSoup, markup, HTML_PARSER)


# Transient statuses worth retrying.  404/403 and friends are deliberately
# absent: retrying a removed novel or an anti-bot block only wastes the
# user's time and makes the rate limiting worse.
_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_MAX_ATTEMPTS = 3
# Cap on a server-supplied Retry-After.  The GUI wraps most of these calls in
# async_loop.run(..., timeout=30), so a large value would eat the whole budget
# and surface as a timeout instead of a rate-limit message.
_MAX_RETRY_AFTER = 8.0
# Used when the server sends no usable Retry-After.
_RETRY_BACKOFF = (1.0, 2.0)


async def _sleep(seconds: float) -> None:
    """Pause between retries.  Tests monkeypatch this to stay instant."""
    await asyncio.sleep(seconds)


class _Response(Protocol):
    @property
    def status_code(self) -> int: ...

    @property
    def text(self) -> str: ...

    @property
    def headers(self) -> Any: ...

    def raise_for_status(self) -> Any: ...


_ResponseT = TypeVar("_ResponseT", bound=_Response)


def _retry_delay(response: _Response, attempt: int) -> float:
    """Seconds to wait before retrying *response* on attempt *attempt*.

    A sane server-supplied ``Retry-After`` wins; anything larger is clamped to
    the cap rather than honoured, and a missing or non-numeric one falls back
    to exponential backoff.
    """
    try:
        seconds = float(response.headers.get("Retry-After", ""))
    except (TypeError, ValueError):
        seconds = 0.0
    if seconds > 0:
        return min(seconds, _MAX_RETRY_AFTER)
    index = attempt - 1
    return _RETRY_BACKOFF[index] if index < len(_RETRY_BACKOFF) else _RETRY_BACKOFF[-1]


async def _request_with_retry(
    request: Callable[[], Awaitable[_ResponseT]],
    *,
    should_retry: Callable[[_ResponseT], bool] | None = None,
) -> _ResponseT:
    """Invoke *request*, retrying transient statuses with backoff.

    Returns the final response without raising on its status so callers can
    decide whether a non-2xx response is a challenge or an error.  A caller
    that treats some transient statuses as terminal (e.g. a 429 anti-bot
    challenge) can pass *should_retry* to stop immediately instead of
    repeatedly hitting the same block.
    """
    response = await request()
    for attempt in range(1, _MAX_ATTEMPTS):
        if response.status_code not in _RETRY_STATUSES:
            break
        if should_retry is not None and not should_retry(response):
            break
        await _sleep(_retry_delay(response, attempt))
        response = await request()
    return response


async def _get_with_retry(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """GET *url*, retrying transient statuses, and return the response.

    Raises via ``response.raise_for_status()`` for whatever is still non-2xx
    once the attempts are spent.
    """
    response = await _request_with_retry(
        lambda: client.get(url, params=params, headers=headers)
    )
    response.raise_for_status()
    return response


async def fetch_soup(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> BeautifulSoup:
    """GET *url*, raise on a non-2xx status, and parse the body off-loop.

    Transient statuses are retried with backoff: novelfire rate-limits bursty
    chapter paging, and without this every 429/500 became a dead end for the
    caller.  Non-transient failures still raise on the first attempt.
    """
    response = await _get_with_retry(client, url, params=params, headers=headers)
    return await parse_html(response.text)


# --------------------------------------------------------------------------
# Cloudflare-aware transport
# --------------------------------------------------------------------------

_BLOCKED_STATUSES = frozenset({403, 429})
_CHALLENGE_MARKER = "Just a moment"
_DEFAULT_IMPERSONATE = "chrome120"


@dataclass(frozen=True)
class FetchResult:
    """Decoded response body plus anti-bot challenge detection."""

    text: str
    blocked: bool


@lru_cache(maxsize=1)
def _curl_cffi_requests() -> Any:
    """Return ``curl_cffi.requests``, or ``None`` when it cannot be imported.

    curl_cffi is a compiled extension that python-for-android cannot
    cross-build reliably, so importing it lazily lets Android fall back to
    httpx instead of failing at import time.
    """
    try:
        from curl_cffi import requests
    except (ImportError, OSError):
        return None
    return requests


class BrowserSession:
    """Thread-safe persistent curl_cffi session with an optional None fallback.

    Returns ``None`` when curl_cffi is unavailable (e.g. Android), letting the
    caller fall back to httpx. Keeping the session in one place lets sources
    reuse Cloudflare clearance cookies without importing curl_cffi themselves.
    """

    def __init__(
        self, *, impersonate: str = _DEFAULT_IMPERSONATE, timeout: float = 30.0
    ):
        self._impersonate = impersonate
        self._timeout = timeout
        self._lock = threading.Lock()
        self._session: Any = None

    def _get_session(self) -> Any:
        requests = _curl_cffi_requests()
        if requests is None:
            return None
        with self._lock:
            if self._session is None:
                self._session = requests.Session(impersonate=self._impersonate)
            return self._session

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> _Response | None:
        session = self._get_session()
        if session is None:
            return None

        def call() -> _Response:
            with self._lock:
                return cast(
                    _Response,
                    session.get(
                        url,
                        params=params,
                        headers=headers,
                        timeout=self._timeout,
                    ),
                )

        return await asyncio.to_thread(call)


def _is_challenge(
    response: _Response,
    *,
    statuses: frozenset[int] = _BLOCKED_STATUSES,
    markers: tuple[str, ...] = (_CHALLENGE_MARKER,),
) -> bool:
    return response.status_code in statuses or any(
        marker in response.text for marker in markers
    )


async def fetch_text(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    impersonate: str | None = _DEFAULT_IMPERSONATE,
    timeout: float = 30.0,
    session: BrowserSession | None = None,
    challenge_statuses: frozenset[int] = _BLOCKED_STATUSES,
    challenge_markers: tuple[str, ...] = (_CHALLENGE_MARKER,),
    challenge_attempts: int = 1,
    challenge_delays: tuple[float, ...] = (),
) -> FetchResult:
    """GET *url* with curl_cffi browser impersonation when available.

    Falls back to *client* when *impersonate* is ``None`` or curl_cffi is
    unavailable (e.g. Android).  Transient statuses are retried with the same
    backoff policy as ``fetch_soup``, except a blocked/challenge response,
    which is returned immediately with ``blocked=True`` instead of raising
    (retrying a rate-limit or challenge only deepens it); every other
    non-2xx status raises.

    *session* supplies a shared persistent curl_cffi session; if curl_cffi is
    unavailable it falls back to *client*.  *challenge_attempts* and
    *challenge_delays* retry challenges before reporting ``blocked=True``.
    """

    async def request_once() -> _Response:
        if session is not None:
            response = await session.get(url, params=params, headers=headers)
            if response is not None:
                return response
            return await client.get(
                url,
                params=params,
                headers=headers,
                timeout=timeout,
            )
        curl_requests = _curl_cffi_requests() if impersonate else None
        if curl_requests is None:
            return await client.get(
                url,
                params=params,
                headers=headers,
                timeout=timeout,
            )
        curl_get = cast(Any, curl_requests).get
        response = await asyncio.to_thread(
            lambda: curl_get(
                url,
                params=params,
                headers=headers,
                impersonate=impersonate,
                timeout=timeout,
            )
        )
        return cast(_Response, response)

    def is_challenge(response: _Response) -> bool:
        return _is_challenge(
            response,
            statuses=challenge_statuses,
            markers=challenge_markers,
        )

    response: _Response | None = None
    attempts = max(1, challenge_attempts)
    for attempt in range(attempts):
        response = await _request_with_retry(
            request_once, should_retry=lambda r: not is_challenge(r)
        )
        if not is_challenge(response) or attempt == attempts - 1:
            break
        if challenge_delays:
            delay = challenge_delays[min(attempt, len(challenge_delays) - 1)]
            await _sleep(delay)

    assert response is not None
    blocked = is_challenge(response)
    if not blocked:
        response.raise_for_status()
    return FetchResult(text=response.text, blocked=blocked)


# --------------------------------------------------------------------------
# User-facing error wording
# --------------------------------------------------------------------------


def _status_code(error: BaseException) -> int | None:
    """Best-effort status code from an HTTP exception.

    Works for ``httpx.HTTPStatusError`` and, because it reads ``.response``
    structurally, for ``curl_cffi.requests.exceptions.HTTPError`` too.
    curl_cffi is imported lazily elsewhere in this module so Android can fall
    back to httpx.
    """
    response = getattr(error, "response", None)
    code = getattr(response, "status_code", None)
    return code if isinstance(code, int) else None


def describe_error(error: BaseException, action: str) -> str:
    """Turn an exception into a short user-facing message.

    *action* is what the caller was doing, e.g. ``"Search failed"`` or
    ``"Failed to fetch chapters"``.  Only genuine network failures are
    described as a connection problem; anything else is named instead, so
    a bug in the app never masquerades as "check your connection".
    """
    status = _status_code(error)
    if status is not None:
        if status == 404:
            detail = "page not found (404)"
        elif status == 403:
            detail = "access denied (403)"
        elif status == 429:
            detail = "rate limited (429), wait a moment and retry"
        elif 500 <= status < 600:
            detail = f"server error ({status}), try again later"
        else:
            detail = f"HTTP {status}"
        return f"{action}: {detail}."
    if isinstance(error, httpx.TimeoutException):
        return f"{action}: timed out. Check your connection."
    if isinstance(error, httpx.TransportError):
        return f"{action}: could not reach the server."
    return f"{action}: unexpected error ({type(error).__name__})."
