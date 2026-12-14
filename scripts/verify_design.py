"""Opt-in integration test for Capture. Leaves two unique DSNs for inspection."""

from pathlib import Path
import hashlib
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from capture import BridgeError


def main():
    name = 'LIB_' + uuid.uuid4().hex[:10]
    spec = server.circuit_layout(
        dict(
            name=name,
            components=[
                dict(
                    kind='OLB',
                    library='pspice/analog.olb',
                    symbol=symbol,
                    ref=symbol + '1',
                    value=value,
                    connections={'1': a, '2': b},
                )
                for symbol, value, a, b in [('R', '1k', 'VIN', 'OUT'), ('C', '10n', 'OUT', 'GND')]
            ],
        )
    )
    result = server.circuit_generate(spec)
    assert result['verification']['passed'], result
    path = Path(result['design']['path'])
    digest = hashlib.sha256(path.read_bytes()).digest()
    edits = [dict(ref='R1', value='33k', footprint='RES_0603')]
    saved = server.capture_edit_copy(name, name + '_B', edits)
    assert saved['name'] == name + '_B'
    assert hashlib.sha256(path.read_bytes()).digest() == digest
    assert server.capture_netlist(name) == server.capture_netlist(name + '_B')
    spec['name'] += '_B'
    spec['components'][0].update(edits[0])
    verify = server.capture_verify(spec)
    assert verify['passed'], verify
    try:
        server.capture_edit_copy(name, name + '_B', edits)
    except BridgeError as exc:
        assert 'exists' in str(exc), exc
    else:
        raise AssertionError('Overwrite allowed')
    print('Verified OLB, layout, copy, properties, nets and overwrite refusal', name)


if __name__ == '__main__':
    main()
