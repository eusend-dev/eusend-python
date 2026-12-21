"""Webhook redelivery requests. Run: python -m unittest discover -s tests -t ."""

import json
import threading
import unittest
from http.server import ThreadingHTTPServer

import eusend
from tests.test_retry import Handler, script, seen


class RedeliverTest(unittest.TestCase):
    server: ThreadingHTTPServer

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        eusend.api_key = "eu_live_x"
        eusend.api_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()

    def setUp(self) -> None:
        seen.clear()
        script.clear()

    def test_redeliver_one(self) -> None:
        script.append((202, {"id": "del_1"}, {}))
        self.assertEqual(eusend.Webhooks.redeliver("wh_1", "del_1")["id"], "del_1")
        self.assertEqual(seen[0]["method"], "POST")
        self.assertEqual(seen[0]["path"], "/webhooks/wh_1/deliveries/del_1/redeliver")

    def test_ids_are_escaped(self) -> None:
        script.append((202, {"id": "x"}, {}))
        eusend.Webhooks.redeliver("wh_1", "../../api-keys")
        self.assertEqual(seen[0]["path"], "/webhooks/wh_1/deliveries/..%2F..%2Fapi-keys/redeliver")

    def test_redeliver_failed(self) -> None:
        script.append((202, {"queued": 3, "remaining": 1}, {}))
        res = eusend.Webhooks.redeliver_failed("wh_1", {"since": "2026-12-19T08:00:00Z"})
        self.assertEqual((res["queued"], res["remaining"]), (3, 1))
        self.assertEqual(seen[0]["path"], "/webhooks/wh_1/deliveries/redeliver")
        self.assertEqual(json.loads(seen[0]["body"] or "{}"), {"since": "2026-12-19T08:00:00Z"})


if __name__ == "__main__":
    unittest.main()
