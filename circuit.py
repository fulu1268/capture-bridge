"""Validate declarative connectivity before any Capture mutation."""

import copy
import re


def identifier(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_+-]{0,63}', value):
        raise ValueError(f'Invalid {label}: use letters, digits, underscore, + or -')
    return value


def validate_symbol(library, symbol):
    if not isinstance(library, str) or not re.fullmatch(
        r'(?:pspice/)?[a-zA-Z0-9_ .+()-]+[.]olb', library, re.I
    ):
        raise ValueError('Select an installed OLB library')
    if (
        not isinstance(symbol, str)
        or not symbol.strip()
        or not re.fullmatch(r'[a-zA-Z0-9_ .+/@()-]{1,100}', symbol)
    ):
        raise ValueError('Invalid OLB package name')


def block_ports(components):
    by_page = {}
    for c in components:
        by_page.setdefault(c['page'], set()).update(c['connections'].values())
    return {
        p: sorted(n for n in nets if any(n in other for q, other in by_page.items() if p != q))
        for p, nets in by_page.items()
    }


def validate_circuit(spec, get_part, *, layout=False):
    if not isinstance(spec, dict):
        raise ValueError('Circuit must be an object')
    result = {'name': identifier(spec.get('name'), 'design name'), 'components': []}
    components = spec.get('components')
    if not isinstance(components, list) or not 1 <= len(components) <= 100:
        raise ValueError('Circuit requires 1..100 components')
    refs, boxes, groups = set(), {}, {}
    if any(not isinstance(c, dict) for c in components):
        raise ValueError('Expected component objects')
    trunks = spec.get('bus_trunks', [])
    if not isinstance(trunks, list) or len(trunks) > 32:
        raise ValueError('Expected up to 32 bus trunks')
    occupied = set()
    for trunk in trunks:
        if not isinstance(trunk, dict) or set(trunk) != {'name', 'start', 'end', 'page', 'x', 'y'}:
            raise ValueError('Bus trunk requires name, page, start, end, x, y')
        name = identifier(trunk['name'], 'bus name')
        page = identifier(trunk['page'], 'bus page')
        first, last, x, y = (trunk[k] for k in ('start', 'end', 'x', 'y'))
        if any(type(i) != int for i in (first, last, x, y)) or not (
            0 <= first <= 511
            and 0 <= last <= 511
            and 1 <= abs(first - last) <= 63
            and 100 <= x <= 2500
            and x % 10 == 0
            and 100 <= y <= 2500
            and y % 10 == 0
        ):
            raise ValueError('Bus needs 2..64 members and grid coordinates')
        members = {(page, name + str(i)) for i in range(min(first, last), max(first, last) + 1)}
        if members & occupied:
            raise ValueError('Overlapping bus members')
        occupied.update(members)
        box = (x - 20, y - 20, x + 170, y + 30 * len(members) + 40)
        page_boxes = boxes.setdefault(page, [])
        if box[3] > 2700 or any(
            box[0] < b[2] and box[2] > b[0] and box[1] < b[3] and box[3] > b[1] for b in page_boxes
        ):
            raise ValueError('Bus outside page or overlapping bus')
        page_boxes.append(box)
    if trunks:
        result['bus_trunks'] = copy.deepcopy(trunks)
    if type(spec.get('route_pairs', False)) is not bool:
        raise ValueError('route_pairs must be boolean')
    if spec.get('route_pairs'):
        if spec.get('join_stubs') or spec.get('hierarchical'):
            raise ValueError('Use route_pairs on flat designs without join_stubs')
        result['route_pairs'] = True
    if type(spec.get('join_stubs', False)) != bool:
        raise ValueError('join_stubs must be boolean')
    if spec.get('join_stubs'):
        result['join_stubs'] = True
    bounds = {}
    ordered = sorted(enumerate(components), key=lambda item: 'x' not in item[1])
    result['components'] = [None] * len(components)
    for index, raw in ordered:
        c = copy.deepcopy(raw)
        ref = identifier(c.get('ref'), 'reference')
        if ref.upper() in refs:
            raise ValueError(f'Duplicate reference {ref}')
        refs.add(ref.upper())
        if 'footprint' in c and (
            not isinstance(c['footprint'], str)
            or not re.fullmatch(r'[A-Za-z0-9_.+-]{1,100}', c['footprint'])
        ):
            raise ValueError('Invalid footprint')
        c['page'] = identifier(c.get('page', 'PAGE1'), 'page name')
        page_boxes = boxes.setdefault(c['page'], [])
        auto = layout and 'x' not in c and 'y' not in c
        for axis in (() if auto else ('x', 'y')):
            if type(c.get(axis)) is not int or not 100 <= c[axis] <= 2500 or c[axis] % 10:
                raise ValueError('Coordinates must be grid-aligned integers (100..2500, step 10)')
        value = c.get('value')
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > 100
            or any(ord(v) < 32 for v in value)
        ):
            raise ValueError('A printable component value is required')
        kind = c.get('kind', 'IC')
        group = None
        if 'physical_ref' in c:
            base = identifier(c['physical_ref'], 'physical ref')
            unit = c.get('unit')
            if (
                kind not in ('IC', 'OLB')
                or type(unit) is not int
                or not 0 <= unit < 26
                or ref != base + chr(65 + unit)
            ):
                raise ValueError('Units must use sequential reference suffixes A..Z')
            identity = tuple(
                c.get(k) for k in ('mpn', 'package', 'library', 'symbol', 'value', 'footprint')
            )
            group = groups.setdefault(
                base.upper(), dict(base=base, kind=kind, identity=identity, units=set(), nets={})
            )
            if (
                base != group['base']
                or group['identity'] != identity
                or kind != group['kind']
                or unit in group['units']
            ):
                raise ValueError('Inconsistent package or duplicate unit')
            group['units'].add(unit)
        if kind in ('R', 'C', 'L'):
            pins = {'1': {'name': '1'}, '2': {'name': '2'}}
            width, height = 140, 100
        elif kind == 'OLB':
            library, symbol = c.get('library'), c.get('symbol')
            validate_symbol(library, symbol)
            unit = c.setdefault('unit', 0)
            if type(unit) is not int or not 0 <= unit <= 63:
                raise ValueError('Expected a zero-based OLB device index (0..63)')
            mapping = c.get('connections')
            if (
                not isinstance(mapping, dict)
                or not 1 <= len(mapping) <= 512
                or any(
                    not isinstance(n, str) or not re.fullmatch('[A-Za-z0-9]{1,8}', n) for n in mapping
                )
            ):
                raise ValueError('Supply the exact OLB pin numbers')
            pins = {n: {'name': n} for n in mapping}
            width, height = 400, max(300, (len(pins) + 3) * 20)
        elif kind == 'IC':
            part = get_part(c.get('mpn'), c.get('package'))
            if part.get('reviewed') is not True:
                raise ValueError(f'{ref} part must be reviewed')
            pins = copy.deepcopy(part['pins'])
            if group:
                group['expected'] = set(pins)
                if not isinstance(c.get('connections'), dict) or not set(c['connections']) <= set(pins):
                    raise ValueError('Unknown IC section pin')
                pins = {n: pins[n] for n in c['connections']}
            if not 2 <= len(pins) <= 64 or any(
                not re.fullmatch(r'(?:[1-9][0-9]*|[A-Z][A-Z0-9]{0,7})', n) for n in pins
            ):
                raise ValueError('Generated symbols require 2..64 numeric or alphanumeric pins')
            for pin in pins.values():
                identifier(pin['name'], 'pin name')
            width, height = 320, ((len(pins) + 1) // 2 + 1) * 20 + 40
        else:
            raise ValueError('Supported kinds: IC, R, C, L, OLB')
        connections = c.get('connections')
        if not isinstance(connections, dict) or set(connections) != set(pins):
            raise ValueError(f'{ref} connections must cover exactly the known pins')
        for net in connections.values():
            identifier(net, 'net name')
        if group:
            for number, net in connections.items():
                if number in group['nets'] and (kind == 'IC' or group['nets'][number] != net):
                    raise ValueError('Repeated or conflicting physical pin')
                group['nets'][number] = net
        positions = (
            ((x, y) for y in range(200, 2501, 100) for x in range(200, 2501, 100))
            if auto
            else [(c['x'], c['y'])]
        )
        for x, y in positions:
            # IC leads extend to x-120 and x+190. Reserve a half-grid margin per side.
            left = 125 if kind == 'IC' else 60
            box = (x - left, y - 40, x + width - left, y + height - 40)
            if auto and (box[2] > 2800 or box[3] > 2700):
                continue
            if not any(
                box[0] < b[2] and box[2] > b[0] and box[1] < b[3] and box[3] > b[1] for b in page_boxes
            ):
                c.update(x=x, y=y)
                break
        else:
            raise ValueError(f'{ref} overlaps another component or has no free position')
        page_boxes.append(box)
        bounds[ref] = box
        c['kind'], c['pins'] = kind, pins
        result['components'][index] = c
    for base, group in groups.items():
        if base in refs:
            raise ValueError('Physical reference already in use')
        if group['kind'] == 'IC' and (
            group['units'] != set(range(len(group['units'])))
            or set(group['nets']) != group['expected']
            or len(group['units']) < 2
        ):
            raise ValueError('Incomplete IC section or pin coverage')
    if type(spec.get('hierarchical', False)) is not bool:
        raise ValueError('hierarchical must be boolean')
    if spec.get('hierarchical'):
        ports = block_ports(result['components'])
        if not 2 <= len(ports) <= 16 or any(not 1 <= len(n) <= 16 for n in ports.values()):
            raise ValueError('Hierarchy needs 2..16 pages, each with 1..16 shared nets')
        if any(len(page) > 56 for page in ports):
            raise ValueError('Shorten child page names to 56 characters')
        result['hierarchical'] = True
    if not occupied <= {
        (c['page'], n) for c in result['components'] for n in c['connections'].values()
    }:
        raise ValueError('Every bus member must appear on its page')
    if result.get('join_stubs'):
        # Only join facing horizontal R pins. Reject any intervening bounding box.
        joins = []
        for left in result['components']:
            if left['kind'] != 'R':
                continue
            for right in result['components']:
                if right['kind'] != 'R' or left['page'] != right['page'] or left['y'] != right['y']:
                    continue
                if right['x'] <= left['x'] or left['connections']['2'] != right['connections']['1']:
                    continue
                a, b = bounds[left['ref']], bounds[right['ref']]
                y = left['y'] + 10
                if not any(
                    box[0] < b[0] and box[2] > a[2] and box[1] <= y <= box[3]
                    for box in boxes[left['page']]
                ):
                    joins.append([left['ref'], right['ref']])
        result['joins'] = joins
    return result


def compare_connectivity(spec, observed):
    expected = {c['ref']: c['connections'] for c in spec['components']}
    actual = {c['ref']: {p['number']: p['net'] for p in c['pins']} for c in observed['components']}
    errors = []
    multi_page = len({c.get('page', 'PAGE1') for c in spec['components']}) > 1
    identities = {}
    for c in observed['components']:
        if len({p['number'] for p in c['pins']}) != len(c['pins']):
            errors.append(f"Duplicate observed pin in {c['ref']}")
        for p in c['pins']:
            net_id = p.get('schematic_net_id')
            if multi_page and not spec.get('hierarchical') and not net_id:
                errors.append(f"Missing schematic net identity: {c['ref']}.{p['number']}")
            if net_id and not spec.get('hierarchical'):
                identities.setdefault(p['net'], set()).add(net_id)
    if sum(map(len, identities.values())) > len(set().union(*identities.values())):
        errors.append('Different net names share a schematic net ID')
    for name, net_ids in identities.items():
        if len(net_ids) > 1:
            errors.append(f'Separate schematic nets share label {name}')
    if len(actual) != len(observed['components']):
        errors.append('Duplicate references in Capture')
    if actual != expected:
        for ref in sorted(set(expected) | set(actual)):
            if expected.get(ref) != actual.get(ref):
                errors.append({'ref': ref, 'expected': expected.get(ref), 'actual': actual.get(ref)})
    return {
        'passed': not errors,
        'errors': errors,
        'component_count': len(actual),
        'schematic_identity_checked': multi_page,
    }
