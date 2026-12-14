"""Non-destructive design revisions and Capture readback exports."""

from copy import deepcopy
from collections import Counter
from circuit import identifier, validate_circuit, compare_connectivity, block_ports

FIELDS = {
    'add': {'component'},
    'delete': {'ref'},
    'replace': {'ref', 'component'},
    'move': {'ref', 'x', 'y'},
    'set_value': {'ref', 'value'},
    'connect': {'ref', 'pin', 'net'},
    'rename_net': {'old', 'new'},
    'set_footprint': {'ref', 'footprint'},
}


def revise(source, name, edits, get_part):
    identifier(name, 'revision name')
    if name.casefold() == source['name'].casefold():
        raise ValueError('Choose a different design name')
    if not isinstance(edits, list) or not 1 <= len(edits) <= 500:
        raise ValueError('Provide 1..500 edits')
    result = deepcopy(source)
    result['name'] = name
    parts = result['components']
    for change in edits:
        op = change.get('op') if isinstance(change, dict) else None
        if not isinstance(op, str) or op not in FIELDS or set(change) != FIELDS[op] | {'op'}:
            raise ValueError(f'Invalid operation or arguments: {op}')
        if op == 'rename_net':
            old, new = change['old'], identifier(change['new'], 'net')
            nets = {v for c in parts for v in c['connections'].values()}
            if old not in nets or new.casefold() in {v.casefold() for v in nets}:
                raise ValueError('Unknown source or destination net already exists')
            for c in parts:
                for pin, net in c['connections'].items():
                    if net == old:
                        c['connections'][pin] = new
            continue
        if op == 'add':
            if not isinstance(change['component'], dict):
                raise ValueError('Expected a component object')
            parts.append(deepcopy(change['component']))
            continue
        matches = [c for c in parts if c['ref'] == change['ref']]
        if len(matches) != 1:
            raise ValueError('Expected exactly one matching reference')
        c = matches[0]
        if op == 'delete':
            parts.remove(c)
        elif op == 'replace':
            replacement = change['component']
            if not isinstance(replacement, dict) or replacement.get('ref') != c['ref']:
                raise ValueError('Replacement must retain the same reference')
            parts[parts.index(c)] = deepcopy(replacement)
        elif op == 'move':
            c.update(x=change['x'], y=change['y'])
        elif op == 'connect':
            pin = change['pin']
            if pin not in c['connections']:
                raise ValueError('Unknown pin')
            c['connections'][pin] = change['net']
        elif op == 'set_footprint':
            c['footprint'] = change['footprint']
        elif op == 'set_value':
            c['value'] = change['value']
            c.pop('value_si', None)
    validate_circuit(result, get_part)
    return result


def export_rows(observed):
    bom, pins, unconnected = [], [], []
    physical = {}
    for c in observed['components']:
        row = {k: c.get(k, '') for k in ('page', 'ref', 'value', 'footprint')}
        base = c.get('physical_ref', c['ref'])
        row['physical_ref'] = base
        physical.setdefault(
            base, dict(ref=base, value=row['value'], footprint=row['footprint'], units=[])
        )['units'].append(c['ref'])
        bom.append(row)
        for pin in c['pins']:
            pins.append({**row, **pin})
            if not pin['net']:
                unconnected.append(f"{c['ref']}.{pin['number']}")
    for item in physical.values():
        item['units'].sort()
    return {
        'physical_bom': list(physical.values()),
        'bom': bom,
        'pins': pins,
        'unconnected': unconnected,
    }


def verify_readback(validated, observed):
    report = compare_connectivity(validated, observed)
    expected = {part['ref']: part for part in validated['components']}
    packages = {}
    counts = Counter(p['physical_ref'] for p in expected.values() if 'physical_ref' in p)
    for actual in observed['components']:
        ref = actual['ref']
        if ref not in expected:
            continue
        part = expected[ref]
        if 'physical_ref' in part:
            base = part['physical_ref']
            package = actual.get('package_name')
            if (
                not package
                or packages.setdefault(base, package) != package
                or actual.get('physical_ref') != base
                or part['unit'] != actual.get('unit')
                or actual.get('package_size', 0) < counts[base]
                or (part['kind'] == 'IC' and actual.get('package_size') != counts[base])
            ):
                report['errors'].append(f'Package or device mismatch: {ref}')
        for field in ('page', 'x', 'y', 'value', 'footprint'):
            if field in part and part[field] != actual.get(field):
                report['errors'].append(
                    dict(ref=ref, field=field, expected=part[field], actual=actual.get(field))
                )
    if validated.get('route_pairs'):
        if 'routes' not in observed:
            report['errors'].append('No route plan returned by the bridge')
        report['routed'] = []
        report['label_only'] = []
        for route in observed.get('routes', []):
            points = route['points']
            if not points:
                report['label_only'].append(route['net'])
                continue
            report['routed'].append(route['net'])
            for (x, y), (u, v) in zip(points, points[1:]):
                if not covers_line(
                    observed.get('segments', []),
                    route['page'],
                    min(x, u),
                    min(y, v),
                    max(x, u),
                    max(y, v),
                ):
                    report['errors'].append(f"Missing routed segment: {route['net']}")
    if validated.get('bus_trunks'):
        buses = observed.get('buses', [])
        count = 0
        for trunk in validated['bus_trunks']:
            size = abs(trunk['start'] - trunk['end']) + 1
            count += size
            label = f"{trunk['name']}[{trunk['start']}..{trunk['end']}]"
            x, y = trunk['x'], trunk['y']
            if not covers_line(buses, trunk['page'], x, y, x, y + 30 * size + 20, label):
                report['errors'].append(f'Bus label or geometry mismatch: {label}')
        if observed.get('bus_entry_count') != count:
            report['errors'].append('Bus entry count differs')
    for first, last in validated.get('joins', []):
        a, b = expected[first], expected[last]
        y = a['y'] + 10
        if not covers_line(observed.get('segments', []), a['page'], a['x'] + 70, y, b['x'] - 50, y):
            report['errors'].append(f'Missing horizontal connection {first} to {last}')
    if report['schematic_identity_checked']:
        report['expand_status'] = observed.get('expand_status')
        data = observed.get('flat_nets', dict(available=False, nets=[]))
        flat = check_flat_nets(data, observed)
        report['flat_nets_complete'] = flat['complete']
        if not flat['complete']:
            report['errors'].append('Incomplete or conflicting native flat netlist')
        if validated.get('hierarchical'):
            ports = block_ports(validated['components'])
            blocks = observed.get('blocks', [])
            if len(blocks) != len(ports) or {b['page'] for b in blocks} != set(ports):
                report['errors'].append('Missing or duplicate child blocks')
            for b in blocks:
                if (
                    b['view'] != 'SUB_' + b['page']
                    or sorted(b['ports']) != ports.get(b['page'])
                    or sorted(b['child_ports']) != ports.get(b['page'])
                ):
                    report['errors'].append(f"Port or view mismatch in {b['page']}")
        elif report['expand_status'] not in (0, 1021, 1022):
            report['errors'].append('Unknown schematic expansion status')
        elif report['expand_status']:
            report['warnings'] = ['Capture Expand returned a nonzero status. Inspect the flat netlist.']
    report['passed'] = not report['errors']
    return report


def expand_buses(circuit, buses):
    if not isinstance(buses, list) or not 1 <= len(buses) <= 128:
        raise ValueError('Provide 1..128 buses')
    result = deepcopy(circuit)
    parts = result.get('components')
    if not isinstance(parts, list) or not 1 <= len(parts) <= 100:
        raise ValueError('Provide 1..100 components')
    by_ref = {}
    for part in parts:
        ref = identifier(part.get('ref'), 'ref')
        if ref.upper() in by_ref or not isinstance(part.setdefault('connections', {}), dict):
            raise ValueError('Duplicate ref or invalid connections')
        by_ref[ref.upper()] = part['connections']
    reserved = {
        net.casefold() for pins in by_ref.values() for net in pins.values() if isinstance(net, str)
    }
    for bus in buses:
        if set(bus) != {'name', 'start', 'end', 'targets'}:
            raise ValueError('Expected name, start, end and targets')
        prefix = identifier(bus['name'], 'bus')
        first, last = bus['start'], bus['end']
        if any(type(i) is not int or not 0 <= i <= 511 for i in (first, last)):
            raise ValueError('Bus indices must be 0..511')
        step = 1 if first <= last else -1
        labels = [identifier(f'{prefix}{i}', 'net') for i in range(first, last + step, step)]
        if any(n.casefold() in reserved for n in labels):
            raise ValueError('Bus labels would merge with existing nets')
        reserved.update(n.casefold() for n in labels)
        if not isinstance(bus['targets'], list) or not 1 <= len(bus['targets']) <= 100:
            raise ValueError('Expected 1..100 bus targets')
        for target in bus['targets']:
            if not isinstance(target, dict) or set(target) != {'ref', 'pins'}:
                raise ValueError('Expected ref and pins')
            mapping = by_ref.get(identifier(target['ref'], 'ref').upper())
            pins = target['pins']
            if mapping is None or not isinstance(pins, list) or len(pins) != len(labels):
                raise ValueError('Unknown target or incorrect bus width')
            for pin, net in zip(pins, labels):
                if not isinstance(pin, str) or not pin.isalnum() or pin in mapping:
                    raise ValueError('Invalid or already connected pin')
                mapping[pin] = net
    return result


def electrical_review(validated):
    nets = {}
    issues, unknown = [], []
    for part in validated['components']:
        for num, net in part['connections'].items():
            pin = part['pins'][num]
            kind = 'passive' if part['kind'] in ('R', 'C', 'L') else pin.get('type')
            node = f"{part['ref']}.{num}"
            if kind not in ('output', 'input', 'passive', 'power', 'nc', 'bidirectional', 'open_drain'):
                unknown.append(node)
            nets.setdefault((part['page'], net), []).append((node, kind))
    for (page, net), nodes in sorted(nets.items()):
        outputs = [n for n, t in nodes if t == 'output']
        nc = [n for n, t in nodes if t == 'nc']
        if len(outputs) > 1:
            issues.append(
                dict(page=page, net=net, rule='multiple_outputs', nodes=outputs, severity='error')
            )
        if nc and len(nodes) > 1:
            issues.append(dict(page=page, net=net, rule='connected_nc', nodes=nc, severity='error'))
        if len(nodes) == 1 and not nc:
            issues.append(
                dict(page=page, net=net, rule='single_pin', nodes=[nodes[0][0]], severity='review')
            )
        if all(t == 'input' for _, t in nodes) and len(nodes) > 1:
            issues.append(
                dict(
                    page=page,
                    net=net,
                    rule='inputs_only',
                    nodes=[n for n, _ in nodes],
                    severity='review',
                )
            )
    status = 'REVIEW' if issues or unknown else 'PASS'
    if any(row['severity'] == 'error' for row in issues):
        status = 'FAIL'
    return dict(status=status, issues=issues, unknown_pins=sorted(unknown), scope='spec_per_page')


def partition(circuit, ref, sections):
    result = deepcopy(circuit)
    parts = result.get('components', [])
    matches = [c for c in parts if c.get('ref') == ref]
    if len(matches) != 1 or matches[0].get('kind', 'IC') != 'IC' or 'physical_ref' in matches[0]:
        raise ValueError('Select one unsplit IC')
    original = matches[0]
    pins = original.get('connections')
    if not isinstance(pins, dict) or not 4 <= len(pins) <= 1664:
        raise ValueError('Expected 4..1664 connected pins')
    if sections is None:
        count = max(2, (len(pins) + 63) // 64)
        base, extra = divmod(len(pins), count)
        ordered = list(pins)
        sections = []
        for i in range(count):
            size = base + (i < extra)
            sections.append(ordered[:size])
            ordered = ordered[size:]
    if not 2 <= len(sections) <= 26 or any(not 2 <= len(section) <= 64 for section in sections):
        raise ValueError('Use 2..26 sections with 2..64 pins each')
    all_pins = [n for group in sections for n in group]
    if sorted(pins) != sorted(all_pins):
        raise ValueError('Assign each pin exactly once')
    units = []
    for i, group in enumerate(sections):
        part = {k: v for k, v in original.items() if k not in ('x', 'y', 'pins')}
        part.update(
            ref=identifier(ref + chr(65 + i), 'unit ref'),
            unit=i,
            physical_ref=ref,
            connections={n: pins[n] for n in group},
        )
        units.append(part)
    index = parts.index(original)
    parts[index : index + 1] = units
    if len(parts) > 100 or len({p['ref'].upper() for p in parts}) != len(parts):
        raise ValueError('Too many units or conflicting references')
    return result


def prepare_libraries(validated, lookup):
    cache = {}
    for c in validated['components']:
        if c['kind'] != 'OLB':
            continue
        key = (c['library'].lower(), c['symbol'])
        if key not in cache:
            cache[key] = {u['unit']: u for u in lookup(*key)['units']}
        unit = cache[key].get(c['unit'])
        if unit is None:
            raise ValueError(f"Unknown OLB unit for {c['ref']}")
        if sorted(p['number'] for p in unit['pins']) != sorted(c['connections']):
            raise ValueError(f"OLB pin mismatch for {c['ref']}")
        for pin in unit['pins']:
            if (
                pin.get('global_pin')
                and not pin.get('visible')
                and c['connections'][pin['number']] != pin['name']
            ):
                raise ValueError(f"Hidden global pin requires {pin['name']}")
        if len(cache[key]) > 1 and 'physical_ref' not in c:
            raise ValueError('Multi-unit OLB needs physical_ref and unit-suffixed ref')
        if 'physical_ref' in c and c['ref'] != c['physical_ref'] + unit['designator']:
            raise ValueError('OLB reference does not match device designator')


def check_flat_nets(data, observed):
    wanted = Counter(
        (f"{part.get('physical_ref',part['ref'])}.{p['number']}", p['net'])
        for part in observed['components']
        for p in part['pins']
        if p['net']
    )
    actual = Counter((node, net['net']) for net in data['nets'] for node in net['nodes'])
    duplicate_labels = [
        n for n, count in Counter(row['net'] for row in data['nets']).items() if count > 1
    ]
    return {
        **data,
        'complete': bool(data['available'] and wanted and wanted == actual and not duplicate_labels),
        'missing': sorted(n for n, _ in (wanted - actual).elements()),
        'unexpected': sorted(n for n, _ in (actual - wanted).elements()),
        'duplicate_labels': duplicate_labels,
    }


def covers_line(lines, page, x1, y1, x2, y2, label=None):
    # Capture splits a bus at each tap and merges collinear scalar wires.
    axis, fixed = ('y', 'x') if x1 == x2 else ('x', 'y')
    anchor, start, finish = (x1, y1, y2) if x1 == x2 else (y1, x1, x2)
    spans = []
    for line in lines:
        if line['page'] != page or (label is not None and line.get('name') != label):
            continue
        if line[fixed + '1'] == line[fixed + '2'] == anchor:
            spans.append(sorted((line[axis + '1'], line[axis + '2'])))
    for left, right in sorted(spans):
        if left > start:
            break
        start = max(start, right)
    return start >= finish


def compose(name, blocks, instances):
    """Resolve explicit ports and keep private net names unique when flattening."""
    if not isinstance(blocks, dict) or not 1 <= len(blocks) <= 100 or not instances:
        raise ValueError('Supply blocks and top-level instances')
    nets, paths, parts = {}, set(), []

    def reserve(label, origin):
        identifier(label, 'net')
        if nets.setdefault(label.casefold(), origin) != origin:
            raise ValueError(f'Net name collision at {label}')
        return label

    def visit(instance, parent_path, ancestry, page, parent_net):
        if not isinstance(instance, dict) or set(instance) != {'name', 'block', 'ports'}:
            raise ValueError('Each instance needs name, block and ports')
        key = identifier(instance['block'], 'block')
        if key in ancestry or len(ancestry) >= 12 or len(paths) >= 200:
            raise ValueError('Cyclic or oversized hierarchy')
        local = identifier(instance['name'], 'instance')
        path = identifier('_'.join((*parent_path, local)), 'instance path')
        if path.casefold() in paths:
            raise ValueError('Duplicate instance path')
        paths.add(path.casefold())
        block = blocks.get(key)
        if not isinstance(block, dict) or set(block) - {'components', 'ports', 'instances'}:
            raise ValueError(f'Unknown or invalid block {key}')
        ports = block.get('ports')
        mapping = instance['ports']
        if not isinstance(ports, list) or not isinstance(mapping, dict) or len(ports) != len(mapping):
            raise ValueError('Invalid port declaration or binding')
        if len({identifier(p, 'port').upper() for p in ports}) != len(ports) or set(mapping) != set(
            ports
        ):
            raise ValueError('Bind every declared port exactly once')
        bound = {pin: parent_net(identifier(net, 'port binding')) for pin, net in mapping.items()}
        used = set()

        def resolve(label):
            identifier(label, 'local net')
            if label in bound:
                used.add(label)
                return bound[label]
            return reserve(path + '_' + label, (path, label))

        rows = block.get('components', [])
        children = block.get('instances', [])
        if not isinstance(rows, list) or not isinstance(children, list) or not (rows or children):
            raise ValueError('Empty or invalid block')
        for raw in rows:
            if (
                len(parts) >= 100
                or not isinstance(raw, dict)
                or not isinstance(raw.get('connections'), dict)
            ):
                raise ValueError('Invalid or oversized component list')
            part = deepcopy(raw)
            ref = identifier(raw.get('ref'), 'component')
            part.update(
                page=page,
                ref=identifier(path + '_' + ref, 'instance reference'),
                connections={k: resolve(n) for k, n in raw['connections'].items()},
            )
            if 'physical_ref' in raw:
                part['physical_ref'] = identifier(path + '_' + raw['physical_ref'], 'package reference')
            parts.append(part)
        for child in children:
            visit(child, (*parent_path, local), (*ancestry, key), page, resolve)
        if used != set(ports):
            raise ValueError(f'Unused ports on {path}: {sorted(set(ports)-used)}')

    for top in instances:
        visit(top, (), (), identifier(top.get('name'), 'page'), lambda n: reserve(n, ('', n)))
    return dict(name=identifier(name, 'design name'), components=parts)
