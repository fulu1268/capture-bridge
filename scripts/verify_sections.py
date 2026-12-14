"""Opt-in Capture checks. Synthetic pin data never enters the part database."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from circuit import validate_circuit
from workflow import partition, verify_readback


def main():
    name = 'GATES_' + uuid.uuid4().hex[:8]
    gates = server.capture_library_part('gate.olb', '74132')['units']
    assert len(gates) == 4
    parts = [
        dict(
            ref='U1' + u['designator'],
            physical_ref='U1',
            kind='OLB',
            library='gate.olb',
            symbol='74132',
            unit=u['unit'],
            value='74132',
            connections={
                p['number']: p['name'] if p['type_code'] == 7 else 'NET' + p['number']
                for p in u['pins']
            },
        )
        for u in gates
    ]
    result = server.circuit_generate(server.circuit_layout(dict(name=name, components=parts)))
    assert result['verification']['passed'], result['verification']
    assert server.capture_flat_nets(name)['complete']
    physical = server.capture_export(name)['physical_bom']
    assert len(physical) == 1 and physical[0]['units'] == ['U1A', 'U1B', 'U1C', 'U1D']
    print('Verified library units', name)

    name = 'SYNTHETIC_' + uuid.uuid4().hex[:8]
    db = dict(
        reviewed=True, pins={str(i): dict(name='PIN' + str(i), type='passive') for i in range(1, 485)}
    )
    source = dict(
        name=name,
        components=[
            dict(
                ref='U1',
                mpn='SYNTHETIC',
                package='TEST',
                value='TEST_ONLY',
                connections={k: 'N' + k for k in db['pins']},
            )
        ],
    )
    spec = validate_circuit(partition(source, 'U1', None), lambda *_: db, layout=True)
    actual = server.client.request('generate', circuit=spec)
    assert len(actual['components']) == 8
    assert {c['physical_ref'] for c in actual['components']} == {'U1'}
    assert {c['package_size'] for c in actual['components']} == {8}
    assert {c['package_name'] for c in actual['components']} == {'MCP_U1'}
    assert len(server.capture_export(name)['physical_bom']) == 1
    assert sum(len(c['pins']) for c in actual['components']) == 484
    assert verify_readback(spec, actual)['passed']
    assert server.capture_flat_nets(name)['complete']
    print('Verified 484 distinct synthetic nets across one package and eight devices', name)


if __name__ == '__main__':
    main()
