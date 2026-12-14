"""Opt-in real Capture test. Creates three uniquely named designs, never overwrites."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import uuid
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--active', action='store_true', help='Read only the focused Capture page')
    args = parser.parse_args()
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'server.py')])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()

        async def call(tool, **args):
            response = await session.call_tool(tool, args)
            if response.isError:
                raise RuntimeError(response.content[0].text)
            return response.structuredContent or json.loads(response.content[0].text)

        names = {t.name for t in (await session.list_tools()).tools}
        assert {'capture_library_search','capture_active_page','capture_export',
                'circuit_revise','capture_capabilities'} <= names
        status = await call('capture_capabilities')
        assert status['protocol'] >= 3
        assert {'capture_library_part','capture_flat_nets','capture_edit_copy','capture_netlist',
                'capture_drc','capture_list_designs','circuit_compose','circuit_erc','circuit_partition','circuit_expand_buses','circuit_layout'} <= names
        if args.active:
            page = await call('capture_active_page')
            rows = await call('capture_export')
            audit = await call('capture_audit')
            assert page['pages'] == rows['pages'] == audit['pages']
            assert len(page['components']) == len(rows['bom']) == audit['component_count']
            assert sum(len(c['pins']) for c in page['components']) == len(rows['pins']) == audit['pin_count']
            assert len(audit['missing_footprints']) == sum(not r['footprint'].strip() for r in rows['bom'])
            print(json.dumps(audit, ensure_ascii=False))
            return
        lib = await call('capture_library_search', library='pspice/analog.olb', query='R')
        assert 'R' in lib['packages']
        print('Library search OK', flush=True)
        name = 'MCP_TEST_' + uuid.uuid4().hex[:8]
        spec = {'name':name, 'components':[
            dict(ref='R1',kind='R',value='10k',x=200,y=200,connections={'1':'IN','2':'OUT'}),
            dict(ref='C1',kind='C',value='1u',x=600,y=200,connections={'1':'OUT','2':'GND'})]}
        original = await call('circuit_generate',circuit=spec)
        assert original['verification']['passed'], original['verification']
        changes = [dict(op='move',ref='C1',x=700,y=400),
                   dict(op='set_value',ref='R1',value='22k'),
                   dict(op='set_footprint',ref='R1',footprint='RES_0603'),
                   dict(op='rename_net',old='OUT',new='SENSE')]
        revision = await call('circuit_revise',circuit=spec,new_name=name+'_B',edits=changes)
        assert revision['components'][0]['value']=='22k'
        result = await call('circuit_generate',circuit=revision)
        assert result['verification']['passed'], result['verification']
        await call('capture_save',name=revision['name'])
        actual = await call('capture_reopen',name=revision['name'])
        report = await call('capture_verify',circuit=revision)
        assert report['passed'], report
        mismatch = await call('capture_verify',circuit={**spec,'name':revision['name']})
        assert not mismatch['passed']
        assert {'value','x','y'} <= {e.get('field') for e in mismatch['errors'] if isinstance(e,dict)}
        parts = {c['ref']:c for c in actual['components']}
        assert parts['R1']['footprint']=='RES_0603' and parts['R1']['value']=='22k', parts
        assert (parts['C1']['x'],parts['C1']['y'])==(700,400), parts
        data = await call('capture_export',name=revision['name'])
        assert len(data['bom'])==2 and sum(p['net']=='SENSE' for p in data['pins'])==2
        audit = await call('capture_audit',name=revision['name'])
        assert not audit['unnamed_or_unconnected'] and audit['pin_count'] == 4, audit
        assert all(r['ref'] != 'R1' for r in audit['missing_footprints']), audit
        prior = await call('capture_inspect',name=name)
        assert any(c['ref']=='R1' and c['value']=='10k' for c in prior['components'])
        bus_name = 'BUS_'+uuid.uuid4().hex[:8]
        source = dict(name=bus_name,join_stubs=True,components=[
            dict(ref='R1',kind='R',value='1k',connections={'2':'MID'}),
            dict(ref='R2',kind='R',value='2k',connections={'1':'MID'})])
        # Each bit has a separate end resistor. Exercise explicit bus geometry.
        source['components'][0]['connections']['1']='DATA1'
        source['components'][1]['connections']['2']='DATA0'
        source['bus_trunks']=[dict(name='DATA',start=1,end=0,page='PAGE1',x=1100,y=300)]
        circuit = await call('circuit_layout',circuit=source)
        bus_result = await call('circuit_generate',circuit=circuit)
        assert bus_result['verification']['passed'], bus_result['verification']
        assert bus_result['design']['bus_entry_count']==2
        await call('capture_save',name=bus_name)
        await call('capture_reopen',name=bus_name)
        assert (await call('capture_verify',circuit=circuit))['passed']
        assert (await call('capture_flat_nets',name=bus_name))['complete']
        print('Verified native bus, entries and direct connection',bus_name)
        print('Verified revision, footprint, BOM, pins and original',actual['path'])

if __name__=='__main__':
    asyncio.run(main())
