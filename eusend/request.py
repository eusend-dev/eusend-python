import json
import random
import time
import urllib.error
import urllib.request
import uuid
from typing import Any, Dict, Generic, List, Optional, TypeVar, Union, cast

from eusend._compat import Literal

import eusend
from eusend._response import to_response
from eusend.exceptions import (
    ApplicationError,
    MissingApiKeyError,
    NoContentError,
    raise_for_code_and_type,
)
from eusend.version import get_version

RequestVerb = Literal["get", "post", "put", "patch", "delete"]
T = TypeVar("T")

ParamsType = Union[Dict[str, Any], List[Any]]

DEFAULT_TIMEOUT = 30.0
# A Retry-After past this is a quota, not a blip: raise the 429 instead of blocking.
MAX_RETRY_AFTER = 60.0
MAX_BACKOFF = 8.0


def generate_idempotency_key() -> str:
    """A random Idempotency-Key, so a send the SDK retries is never delivered twice."""
    return str(uuid.uuid4())


def with_generated_idempotency_key(options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """``options`` with an ``idempotency_key`` when it has none and retries are on."""
    merged = dict(options or {})
    if not merged.get("idempotency_key") and getattr(eusend, "max_retries", 0):
        merged["idempotency_key"] = generate_idempotency_key()
    return merged


def _retry_delay(attempt: int, retry_after: Optional[str]) -> float:
    try:
        seconds = float(retry_after) if retry_after is not None else -1.0
    except ValueError:
        seconds = -1.0
    if seconds >= 0:
        return seconds
    backoff = min(MAX_BACKOFF, 0.5 * (2**attempt))
    return backoff / 2 + random.random() * (backoff / 2)


def _error_code(raw: bytes) -> Optional[str]:
    try:
        code = json.loads(raw).get("code")
        return code if isinstance(code, str) else None
    except (ValueError, AttributeError):
        return None


def _open(req: urllib.request.Request) -> Any:
    """``urlopen`` with the retries ``eusend.max_retries`` describes.

    Returns the open response, or raises the last ``HTTPError``/``URLError``. An
    ``HTTPError`` that was read to decide on a retry has its body replaced, so the
    caller can still read it.
    """
    repeatable = req.get_method() == "GET" or req.has_header("Idempotency-key")
    max_retries = max(0, int(getattr(eusend, "max_retries", 0) or 0))
    attempt = 0
    while True:
        can_retry = attempt < max_retries
        try:
            return urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT)
        except urllib.error.HTTPError as exc:
            status = exc.code
            if not can_retry or not (status in (429, 500) or status >= 502):
                raise
            raw = exc.read()
            exc.read = lambda *_args, _raw=raw: _raw  # type: ignore[method-assign]
            retry = _error_code(raw) == "RATE_LIMITED" if status == 429 else repeatable
            delay = _retry_delay(attempt, exc.headers.get("Retry-After") if exc.headers else None)
            if not retry or delay > MAX_RETRY_AFTER:
                raise
            exc.close()
        except urllib.error.URLError:
            if not (can_retry and repeatable):
                raise
            delay = _retry_delay(attempt, None)
        time.sleep(delay)
        attempt += 1


class Request(Generic[T]):
    """A single HTTP request to the Eusend API.

    Configuration (``eusend.api_key``, ``eusend.api_url``) is read at call time
    from the module, mirroring resend-python.
    """

    def __init__(
        self,
        path: str,
        params: Optional[ParamsType] = None,
        verb: RequestVerb = "get",
        options: Optional[Dict[str, Any]] = None,
    ):
        self.path = path
        self.params = params
        self.verb = verb
        self.options = options or {}

    def perform(self) -> Optional[T]:
        if not eusend.api_key:
            raise MissingApiKeyError()

        url = f"{eusend.api_url}{self.path}"
        data = json.dumps(self.params).encode("utf-8") if self.params is not None else None

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {eusend.api_key}",
            "User-Agent": f"eusend-python:{get_version()}",
        }
        if self.verb == "post" and self.options.get("idempotency_key"):
            headers["Idempotency-Key"] = str(self.options["idempotency_key"])

        req = urllib.request.Request(url, data=data, method=self.verb.upper(), headers=headers)

        try:
            with _open(req) as resp:
                raw = resp.read()
                if resp.status == 204 or not raw:
                    return None
                return cast(T, to_response(json.loads(raw), dict(resp.headers)))
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            message = "Request failed"
            code = "INTERNAL_ERROR"
            try:
                payload = json.loads(raw)
                message = payload.get("error") or message
                code = payload.get("code") or code
            except (ValueError, AttributeError):
                pass
            raise_for_code_and_type(
                code=code,
                message=message,
                status_code=exc.code,
                headers=dict(exc.headers or {}),
            )
        except urllib.error.URLError as exc:
            raise ApplicationError(
                message=f"Network request failed: {exc.reason}",
                code="application_error",
            ) from None

    def perform_with_content(self) -> T:
        resp = self.perform()
        if resp is None:
            raise NoContentError()
        return resp

    def perform_raw(self, accept: str = "application/json") -> bytes:
        """Return the raw response body, undecoded.

        For the endpoints that answer with something other than JSON — the suppression
        list export is CSV — where ``perform``'s ``json.loads`` would reject a perfectly
        good response. Errors are still JSON, and are raised the same way.
        """
        if not eusend.api_key:
            raise MissingApiKeyError()

        headers = {
            "Accept": accept,
            "Authorization": f"Bearer {eusend.api_key}",
            "User-Agent": f"eusend-python:{get_version()}",
        }
        req = urllib.request.Request(
            f"{eusend.api_url}{self.path}", method=self.verb.upper(), headers=headers
        )

        try:
            with _open(req) as resp:
                return cast(bytes, resp.read())
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            message = "Request failed"
            code = "INTERNAL_ERROR"
            try:
                payload = json.loads(raw)
                message = payload.get("error") or message
                code = payload.get("code") or code
            except (ValueError, AttributeError):
                pass
            raise_for_code_and_type(
                code=code,
                message=message,
                status_code=exc.code,
                headers=dict(exc.headers or {}),
            )
            raise  # unreachable — raise_for_code_and_type always raises
        except urllib.error.URLError as exc:
            raise ApplicationError(
                message=f"Network request failed: {exc.reason}",
                code="application_error",
            ) from None
