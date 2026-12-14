import io
import unittest
import urllib.error
from email.message import Message
from unittest import mock

from pipelines.charging_prices import http


def _error(code, headers=None):
    msg = Message()
    for k, v in (headers or {}).items():
        msg[k] = v
    return urllib.error.HTTPError("https://example.test", code, "err", msg, io.BytesIO(b""))


class _Resp:
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b'{"ok": true}'


class GetBytesTest(unittest.TestCase):
    def test_rate_limit_waits_long_enough_then_succeeds(self):
        waits = []
        side = [_error(429), _error(429, {"Retry-After": "90"}), _Resp()]
        with mock.patch("urllib.request.urlopen", side_effect=side):
            body = http.get_json("https://example.test", sleep=waits.append)
        self.assertEqual(body, {"ok": True})
        self.assertEqual(waits, [http.RATE_LIMIT_WAIT, 90.0])

    def test_server_errors_back_off_quickly(self):
        waits = []
        with mock.patch("urllib.request.urlopen", side_effect=[_error(503), _error(503), _Resp()]):
            http.get_bytes("https://example.test", sleep=waits.append)
        self.assertEqual(waits, [2.0, 4.0])

    def test_gives_up_after_retries(self):
        waits = []
        with mock.patch("urllib.request.urlopen", side_effect=[_error(429)] * 3):
            with self.assertRaises(urllib.error.HTTPError):
                http.get_bytes("https://example.test", retries=2, sleep=waits.append)
        self.assertEqual(len(waits), 2)

    def test_other_errors_are_not_retried(self):
        with mock.patch("urllib.request.urlopen", side_effect=[_error(404)]):
            with self.assertRaises(urllib.error.HTTPError):
                http.get_bytes("https://example.test", sleep=lambda s: None)


if __name__ == "__main__":
    unittest.main()
