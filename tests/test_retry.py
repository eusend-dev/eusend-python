"""Retry behaviour against a local HTTP server. Run: python -m unittest discover -s tests -t ."""

import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple

import eusend
from eusend.exceptions import EusendError

Reply = Tuple[int, Dict[str, Any], Dict[str, str]]
seen: List[Dict[str, Optional[str]]] = []
script: List[Reply] = []


class Handler(BaseHTTPRequestHandler):
    def _handle(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        seen.append(
            {
                "method": self.command,
                "path": self.path,
                "key": self.headers.get("Idempotency-Key"),
                "body": body,
            }
        )
        status, payload, headers = script.pop(0) if script else (200, {"id": "em_1"}, {})
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = _handle

    def log_message(self, *_args: Any) -> None:
        pass


def rate_limited(retry_after: str = "0") -> Reply:
    return (429, {"error": "Rate limit exceeded", "code": "RATE_LIMITED"}, {"Retry-After": retry_after})


def unavailable() -> Reply:
    return (503, {"error": "Unavailable", "code": "INTERNAL_ERROR"}, {})


SEND: Dict[str, Any] = {"from": "a@example.com", "to": "b@example.com", "subject": "Hi", "text": "Hi"}


class RetryTest(unittest.TestCase):
    server: ThreadingHTTPServer

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        eusend.api_key = "eu_test_x"
        eusend.api_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()

    def setUp(self) -> None:
        seen.clear()
        script.clear()
        eusend.max_retries = 2

    def raises(self, fn: Callable[[], Any]) -> EusendError:
        with self.assertRaises(EusendError) as ctx:
            fn()
        return ctx.exception

    def test_rate_limited_waits_for_retry_after(self) -> None:
        script.append(rate_limited("1"))
        started = time.monotonic()
        eusend.Emails.get("em_1")
        self.assertEqual(len(seen), 2)
        self.assertGreaterEqual(time.monotonic() - started, 0.95)

    def test_send_keeps_one_generated_key_and_body(self) -> None:
        script.extend([unavailable(), rate_limited()])
        self.assertEqual(eusend.Emails.send(SEND)["id"], "em_1")
        self.assertEqual(len(seen), 3)
        self.assertEqual(len(seen[0]["key"] or ""), 36)
        self.assertEqual({s["key"] for s in seen}, {seen[0]["key"]})
        self.assertEqual({s["body"] for s in seen}, {seen[0]["body"]})

    def test_caller_key_is_used(self) -> None:
        eusend.Batch.send([SEND], options={"idempotency_key": "order-42"})
        self.assertEqual(seen[0]["key"], "order-42")

    def test_each_send_gets_its_own_key(self) -> None:
        eusend.Emails.send(SEND)
        eusend.Emails.send(SEND)
        self.assertNotEqual(seen[0]["key"], seen[1]["key"])

    def test_5xx_on_post_without_key_is_not_retried(self) -> None:
        script.append(unavailable())
        err = self.raises(lambda: eusend.Domains.create("example.com"))
        self.assertEqual(err.status_code, 503)
        self.assertEqual(len(seen), 1)

    def test_quota_429_is_not_retried(self) -> None:
        script.append((429, {"error": "Monthly", "code": "MONTHLY_LIMIT_EXCEEDED"}, {}))
        err = self.raises(lambda: eusend.Emails.send(SEND))
        self.assertEqual(err.code, "MONTHLY_LIMIT_EXCEEDED")
        self.assertEqual(len(seen), 1)

    def test_long_retry_after_raises(self) -> None:
        script.append(rate_limited("300"))
        err = self.raises(lambda: eusend.Emails.get("em_1"))
        self.assertEqual(err.code, "RATE_LIMITED")
        self.assertEqual(err.headers.get("Retry-After"), "300")
        self.assertEqual(len(seen), 1)

    def test_gives_up_after_max_retries(self) -> None:
        script.extend([rate_limited()] * 4)
        err = self.raises(lambda: eusend.Emails.get("em_1"))
        self.assertEqual(err.code, "RATE_LIMITED")
        self.assertEqual(len(seen), 3)

    def test_max_retries_zero_disables_retries_and_keys(self) -> None:
        eusend.max_retries = 0
        script.append(rate_limited())
        self.raises(lambda: eusend.Emails.send(SEND))
        self.assertEqual(len(seen), 1)
        self.assertIsNone(seen[0]["key"])


if __name__ == "__main__":
    unittest.main()
