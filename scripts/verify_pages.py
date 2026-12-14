"""Live cross-page test. Requires an open Capture bridge and closed page editors."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


def main():
    name = 'PAGE_' + uuid.uuid4().hex[:8]
    parts = [
        dict(ref='R1', kind='R', page='A', value='10k', connections={'1': 'VIN', '2': 'LINK'}),
        dict(ref='R2', kind='R', page='B', value='22k', connections={'1': 'LINK', '2': 'GND'}),
    ]
    spec = server.circuit_layout(dict(name=name, components=parts))
    result = server.circuit_generate(spec)
    flat = server.capture_flat_nets(name)
    print(name, result['verification'], flat)
    assert flat['complete'] and result['verification']['passed']
    assert any(n['net'] == 'LINK' and sorted(n['nodes']) == ['R1.2', 'R2.1'] for n in flat['nets'])
    server.capture_reopen(name)
    assert server.capture_flat_nets(name)['complete']
    assert server.capture_verify(spec)['passed']


if __name__ == '__main__':
    main()
