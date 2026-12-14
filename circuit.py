"""Validate declarative connectivity before any Capture mutation."""
import copy
import re


def identifier(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_+-]{0,63}', value):
        raise ValueError(f'Invalid {label}: use letters, digits, underscore, + or -')
    return value


def validate_circuit(spec, get_part):
    if not isinstance(spec, dict):
        raise ValueError('Circuit must be an object')
    result = {'name': identifier(spec.get('name'), 'design name'), 'components': []}
    components = spec.get('components')
    if not isinstance(components, list) or not 1 <= len(components) <= 100:
        raise ValueError('Circuit requires 1..100 components')
    refs, boxes = set(), {}
    for raw in components:
        c = copy.deepcopy(raw)
        ref = identifier(c.get('ref'), 'reference')
        if ref in refs:
            raise ValueError(f'Duplicate reference {ref}')
        refs.add(ref)
        c['page'] = identifier(c.get('page', 'PAGE1'), 'page name')
        page_boxes = boxes.setdefault(c['page'], [])
        for axis in ('x', 'y'):
            if type(c.get(axis)) is not int or not 100 <= c[axis] <= 2500 or c[axis] % 10:
                raise ValueError('Coordinates must be grid-aligned integers (100..2500, step 10)')
        value = c.get('value')
        if not isinstance(value, str) or not value.strip() or len(value) > 100 or any(ord(v) < 32 for v in value):
            raise ValueError('A printable component value is required')
        kind = c.get('kind', 'IC')
        if kind in ('R', 'C', 'L'):
            pins = {'1': {'name': '1'}, '2': {'name': '2'}}
            width, height = 140, 100
        elif kind == 'IC':
            part = get_part(c.get('mpn'), c.get('package'))
            if part.get('reviewed') is not True:
                raise ValueError(f'{ref} part must be reviewed')
            pins = copy.deepcopy(part['pins'])
            if not 2 <= len(pins) <= 64 or any(not re.fullmatch(r'(?:[1-9][0-9]*|[A-Z][A-Z0-9]{0,7})', n) for n in pins):
                raise ValueError('Generated symbols require 2..64 numeric or alphanumeric pins')
            for pin in pins.values():
                identifier(pin['name'], 'pin name')
            width, height = 260, ((len(pins) + 1) // 2 + 1) * 20 + 40
        else:
            raise ValueError('Supported kinds: IC, R, C, L')
        connections = c.get('connections')
        if not isinstance(connections, dict) or set(connections) != set(pins):
            raise ValueError(f'{ref} connections must cover exactly the known pins')
        for net in connections.values():
            identifier(net, 'net name')
        box = (c['x'] - 60, c['y'] - 40, c['x'] + width - 60, c['y'] + height - 40)
        if any(box[0] < b[2] and box[2] > b[0] and box[1] < b[3] and box[3] > b[1] for b in page_boxes):
            raise ValueError(f'{ref} overlaps another component or its wire stubs')
        page_boxes.append(box)
        c['kind'], c['pins'] = kind, pins
        result['components'].append(c)
    return result


def compare_connectivity(spec, observed):
    expected = {c['ref']: c['connections'] for c in spec['components']}
    actual = {c['ref']: {p['number']: p['net'] for p in c['pins']} for c in observed['components']}
    errors = []
    multi_page=len({c.get('page','PAGE1') for c in spec['components']})>1
    identities={}
    for c in observed['components']:
        if len({p['number'] for p in c['pins']})!=len(c['pins']):
            errors.append(f"Duplicate observed pin in {c['ref']}")
        for p in c['pins']:
            net_id=p.get('schematic_net_id')
            if multi_page and not net_id:
                errors.append(f"Missing schematic net identity: {c['ref']}.{p['number']}")
            if net_id:
                identities.setdefault(p['net'],set()).add(net_id)
    for name,net_ids in identities.items():
        if len(net_ids)>1:
            errors.append(f'Separate schematic nets share label {name}')
    if len(actual) != len(observed['components']):
        errors.append('Duplicate references in Capture')
    if actual != expected:
        for ref in sorted(set(expected) | set(actual)):
            if expected.get(ref) != actual.get(ref):
                errors.append({'ref': ref, 'expected': expected.get(ref), 'actual': actual.get(ref)})
    return {'passed': not errors, 'errors': errors, 'component_count': len(actual),
            'schematic_identity_checked':multi_page}
