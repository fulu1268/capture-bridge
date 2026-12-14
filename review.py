"""Deterministic, evidence-labeled schematic review. Never executes rule code."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from circuit import compare_connectivity, identifier, validate_circuit
from workflow import electrical_review, verify_readback

KINDS={'footprints','erc','capture_readback','connectivity','capture_values','pin_net','value','divider','temperature','part_reviewed','manual'}

def number(value):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('Checklist numbers must be finite real numbers')
    return value

def component_value(component):
    """Use the same displayed value Capture receives, rejecting conflicting metadata."""
    value=component.get('value','')
    match=re.fullmatch(r'([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)([pnumkMG]?)',value)
    if not match: raise ValueError('Unsupported passive value notation')
    scale={'':1,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'M':1e6,'G':1e9}
    actual=number(float(match[1])*scale[match[2]])
    if 'value_si' in component and not math.isclose(actual,number(component['value_si']),rel_tol=1e-12):
        raise ValueError('Displayed value and value_si disagree')
    return actual


def review_circuit(spec, checklist, get_part, observed=None):
    canonical=json.dumps(spec,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    checks=checklist.get('checks') if isinstance(checklist,dict) else None
    if not isinstance(checks,list) or not 1<=len(checks)<=500:
        raise ValueError('Checklist requires 1..500 checks')
    ids=set()
    for check in checks:
        if not isinstance(check,dict) or not isinstance(check.get('id'),str) or not check['id'] or not check.get('title'):
            raise ValueError('Every check requires a unique id and title')
        if check['id'] in ids: raise ValueError('Duplicate checklist id')
        ids.add(check['id'])
        if check.get('kind') not in KINDS: raise ValueError('Unsupported checklist kind')
        for key in ('min_c','max_c','expected_si','reference_v','target_v','relative_tolerance'):
            if key in check: number(check[key])
    components=spec.get('components',[])
    if not isinstance(components,list) or not components:
        raise ValueError('Review requires a nonempty circuit')
    by_ref={c['ref']:c for c in components}
    if len(by_ref)!=len(components): raise ValueError('Duplicate component references')
    rows=[]
    for check in checks:
        kind=check['kind']
        row={k:check[k] for k in ('id','title','kind')}
        row.update(status='NOT_RUN',scope='specification',evidence={})
        if 'source' in check: row['source']=check['source']
        if 'accepted_exception' in check: row['accepted_exception']=check['accepted_exception']
        try:
            if kind=='manual':
                row['reason']='Requires independent engineering evidence; caller PASS claims are not accepted.'
            elif kind=='footprints':
                row['scope']='capture_observation'
                if observed is None:
                    row['reason']='Capture was not inspected.'
                else:
                    names={c['ref']:c.get('footprint','').strip() for c in observed['components']}
                    missing=sorted(ref for ref in by_ref if not names.get(ref))
                    mismatch=sorted(ref for ref,c in by_ref.items() if c.get('footprint')
                                    and names.get(ref) and c['footprint']!=names[ref])
                    passed=(not missing and not mismatch and set(names)==set(by_ref)
                            and len(names)==len(observed['components']))
                    row.update(status='PASS' if passed else 'FAIL',
                               evidence=dict(missing=missing,mismatched=mismatch,
                                             unexpected=sorted(set(names)-set(by_ref))))
            elif kind=='erc':
                result=electrical_review(validate_circuit(spec,get_part))
                row.update(evidence=result,status='NOT_RUN' if result['status']=='REVIEW' else result['status'])
                if result['status']=='REVIEW':
                    row['reason']='Unresolved pins or net warnings require review.'
            elif kind=='capture_readback':
                row['scope']='capture_observation'
                if observed is None:
                    row['reason']='Capture was not inspected.'
                else:
                    result=verify_readback(validate_circuit(spec,get_part),observed)
                    row.update(status='PASS' if result['passed'] else 'FAIL',evidence=result)
            elif kind=='capture_values':
                row['scope']='capture_observation'
                if observed is None:
                    row['reason']='Capture was not inspected.'
                else:
                    expected={c['ref']:c['value'] for c in components}
                    actual={c['ref']:c.get('value') for c in observed['components']}
                    errors=[{'ref':r,'expected':expected.get(r),'actual':actual.get(r)}
                            for r in sorted(set(expected)|set(actual)) if expected.get(r)!=actual.get(r)]
                    passed=not errors and len(actual)==len(observed['components'])
                    row.update(status='PASS' if passed else 'FAIL',evidence={'errors':errors})
            elif kind=='connectivity':
                row['scope']='capture_observation'
                if observed is None:
                    row['reason']='Capture was not inspected.'
                else:
                    if spec.get('hierarchical') or len({c.get('page','PAGE1') for c in components})>1:
                        result=verify_readback(spec,observed)
                    else:
                        result=compare_connectivity(spec,observed)
                    row.update(status='PASS' if result['passed'] else 'FAIL',evidence=result)
            elif kind=='part_reviewed':
                c=by_ref[check['ref']]
                part=get_part(c['mpn'],c['package'])
                passed=part.get('reviewed') is True and bool(part.get('pins'))
                row.update(status='PASS' if passed else 'FAIL',evidence={'mpn':c['mpn'],'package':c['package'],'reviewed':part.get('reviewed'),'limitations':part.get('limitations',[])})
            elif kind=='temperature':
                c=by_ref[check['ref']]
                part=get_part(c['mpn'],c['package'])
                fact=next((f for f in part.get('facts',[]) if f.get('name')=='operating_temperature_c'),None)
                if not fact or not fact.get('source'):
                    row['reason']='No sourced operating-temperature range in Knowledge DB.'
                else:
                    lo,hi=number(check['min_c']),number(check['max_c'])
                    if lo>hi: raise ValueError('Temperature bounds are reversed')
                    bounds=fact['value']
                    passed=lo>=number(bounds['min']) and hi<=number(bounds['max'])
                    row.update(status='PASS' if passed else 'FAIL',evidence={'required_c':[lo,hi],'rated_c':bounds,'source':fact['source']})
            elif kind=='pin_net':
                identifier(check['net'],'expected net')
                actual=by_ref[check['ref']]['connections'][check['pin']]
                row.update(status='PASS' if actual==check['net'] else 'FAIL',evidence={'expected':check['net'],'actual':actual})
            elif kind=='value':
                actual=component_value(by_ref[check['ref']])
                target=number(check['expected_si']); tol=number(check.get('relative_tolerance',0))
                if tol<0 or target<=0: raise ValueError('Invalid target or tolerance')
                row.update(status='PASS' if abs(actual-target)<=target*tol else 'FAIL',evidence={'target_si':target,'actual_si':actual})
            elif kind=='divider':
                top,bottom=by_ref[check['top']],by_ref[check['bottom']]
                rt,rb=component_value(top),component_value(bottom)
                if rt<=0 or rb<=0: raise ValueError('Divider resistances must be positive')
                topnets=set(top['connections'].values()); botnets=set(bottom['connections'].values())
                topology=(top.get('kind')=='R' and bottom.get('kind')=='R' and topnets=={check['output_net'],check['feedback_net']} and botnets=={check['feedback_net'],check['ground_net']})
                output=number(check['reference_v'])*(1+rt/rb)
                target=number(check['target_v']); tol=number(check['relative_tolerance'])
                if target<=0 or tol<0: raise ValueError('Invalid divider target/tolerance')
                passed=topology and abs(output-target)<=target*tol
                row.update(status='PASS' if passed else 'FAIL',evidence={'nominal_output_v':output,'target_v':target,'topology_matches':topology,'note':'Nominal calculation only; reference/resistor tolerance, load and stability require separate checks.'})
        except (KeyError,StopIteration) as exc:
            row.update(status='FAIL',reason=f'Missing component or required field: {exc}')
        except ValueError as exc:
            row.update(status='FAIL',reason=str(exc))
        rows.append(row)
    counts=dict(Counter(r['status'] for r in rows))
    return {'spec_sha256':hashlib.sha256(canonical.encode()).hexdigest(),
            'checklist_sha256':hashlib.sha256(json.dumps(checklist,sort_keys=True,allow_nan=False).encode()).hexdigest(),
            'created_utc':datetime.now(timezone.utc).isoformat(),
            'name':spec.get('name'),'capture_observed':observed is not None,
            'checks':rows,'summary':counts,
            'release_ready':False,
            'checklist_passed':all(r['status']=='PASS' for r in rows),
            'note':'Checklist results are scoped evidence, not fabrication approval or a substitute for ERC, power/thermal/signal-integrity verification.'}
