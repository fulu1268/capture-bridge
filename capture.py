"""Bounded JSON transport to the in-process Capture Tcl bridge. No retries."""

import json
import socket


class BridgeError(RuntimeError):
    pass


class CaptureClient:
    def __init__(self, port=47821, timeout=30):
        self.port, self.timeout = port, timeout

    def request(self, command, **arguments):
        if command not in {
            'drc',
            'list_designs',
            'library_part',
            'flat_nets',
            'edit_copy',
            'capabilities',
            'library_search',
            'active_page',
            'status',
            'generate',
            'inspect',
            'save',
            'reopen',
        }:
            raise ValueError('Unsupported bridge command')
        payload = (
            json.dumps({'command': command, **arguments}, ensure_ascii=True, allow_nan=False).encode(
                'ascii'
            )
            + b'\n'
        )
        if len(payload) > 262144:
            raise ValueError('Request exceeds 256 KiB')
        try:
            with socket.create_connection(('127.0.0.1', self.port), timeout=self.timeout) as conn:
                conn.sendall(payload)
                with conn.makefile('rb') as stream:
                    line = stream.readline(1048577)
        except OSError as exc:
            raise BridgeError(
                'Capture transport failed; mutation outcome is unknown. Inspect before retrying.'
            ) from exc
        if len(line) > 1048576 or not line.endswith(b'\n'):
            raise BridgeError('Invalid or incomplete bridge response; outcome may be unknown')
        try:
            response = json.loads(line)
        except (ValueError, UnicodeError) as exc:
            raise BridgeError('Invalid JSON bridge response') from exc
        if not isinstance(response, dict) or type(response.get('ok')) is not bool:
            raise BridgeError('Invalid response envelope')
        if not response['ok']:
            raise BridgeError(str(response.get('error', 'Capture operation failed')))
        if 'result' not in response:
            raise BridgeError('Missing bridge result')
        return response['result']
