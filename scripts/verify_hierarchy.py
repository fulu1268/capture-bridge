"""Opt-in verification of real hierarchical links across two child schematics."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


def main():
    name = 'HIER_' + uuid.uuid4().hex[:8]
    blocks = {
        'TAP': dict(
            ports=['IN', 'OUT'],
            components=[dict(ref='R1', kind='R', value='10k', connections={'1': 'IN', '2': 'OUT'})],
        )
    }
    source = server.circuit_compose(
        name,
        blocks,
        [
            dict(name='UPPER', block='TAP', ports={'IN': 'VIN', 'OUT': 'SENSE'}),
            dict(name='LOWER', block='TAP', ports={'IN': 'SENSE', 'OUT': 'GND'}),
        ],
    )
    source['hierarchical'] = True
    print(name, flush=True)
    result = server.circuit_generate(source)
    print(result['design'].get('blocks'), result['design'].get('flat_nets'))
    assert result['verification']['passed'], result['verification']
    server.capture_save(name)
    server.capture_reopen(name)
    assert server.capture_verify(source)['passed']
    print('Verified native hierarchy', name)


if __name__ == '__main__':
    main()
