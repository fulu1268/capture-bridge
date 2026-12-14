"""Opt-in actual pin routing and obstacle avoidance in Capture 26.1."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


def main():
    spec = dict(
        name='ROUTE_' + uuid.uuid4().hex[:8],
        route_pairs=True,
        components=[
            dict(ref='R1', kind='R', value='10k', x=200, y=200, connections={'1': 'VIN', '2': 'LINK'}),
            dict(ref='C1', kind='C', value='1u', x=800, y=500, connections={'1': 'LINK', '2': 'REF'}),
            dict(
                ref='D1',
                kind='OLB',
                library='discrete.olb',
                symbol='DIODE31',
                value='D',
                x=1400,
                y=800,
                connections={'3': 'REF', '1': 'GND'},
            ),
            dict(
                ref='R2', kind='R', value='1k', x=400, y=200, connections={'1': 'BIAS', '2': 'RETURN'}
            ),
        ],
    )
    result = server.circuit_generate(spec)
    name = spec['name']
    print(name, result['design']['routes'])
    report = result['verification']
    assert report['passed'] and set(report['routed']) == {'LINK', 'REF'}, report
    assert server.capture_flat_nets(name)['complete']
    server.capture_save(name)
    server.capture_reopen(name)
    assert server.capture_verify(spec)['passed']
    print('Verified routed wire geometry and nets', name)


if __name__ == '__main__':
    main()
