import io
import json
import unittest
from unittest.mock import patch, MagicMock
from capture import CaptureClient, BridgeError


class CaptureTests(unittest.TestCase):
    def call_with(self, response):
        conn = MagicMock()
        conn.__enter__.return_value = conn
        conn.makefile.return_value = io.BytesIO(response)
        with patch('capture.socket.create_connection', return_value=conn):
            return CaptureClient().request('status')

    def test_success(self):
        self.assertEqual(self.call_with(b'{"ok":true,"result":{"version":"26.1"}}\n'), {'version': '26.1'})

    def test_partial_failure_propagates(self):
        with self.assertRaisesRegex(BridgeError, 'partial'):
            self.call_with(b'{"ok":false,"error":"partial design exists"}\n')

    def test_bad_response(self):
        for response in (b'{}\n', b'{"ok":true}', b'not json\n'):
            with self.subTest(response=response), self.assertRaises(BridgeError):
                self.call_with(response)

    def test_timeout_is_not_retried(self):
        with patch('capture.socket.create_connection', side_effect=TimeoutError) as connect:
            with self.assertRaisesRegex(BridgeError, 'unknown'):
                CaptureClient().request('generate', circuit={})
            self.assertEqual(connect.call_count, 1)

    def test_arbitrary_command_rejected(self):
        with self.assertRaises(ValueError):
            CaptureClient().request('eval', code='exec bad')
