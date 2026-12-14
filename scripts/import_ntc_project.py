"""Rebuild the source-backed project KB from local, unmodified vendor PDFs."""
import hashlib,json,logging
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from knowledge import KnowledgeStore
logging.getLogger('pypdf').setLevel(logging.ERROR)
BASE=Path(__file__).resolve().parents[1]
SRC=BASE/'runtime/ntc-design'
OUT=BASE/'examples/ntc-fpga'
s=KnowledgeStore(BASE/'runtime/knowledge.sqlite3')
manifest={}
def doc(key,file,title,revision,url):
    r=s.import_document(SRC/file,title,revision)
    manifest[key]={'file':file,'title':title,'revision':revision,'url':url,**r}
    return r['document_id']
ntc=doc('ntc','ntcle100.pdf','Vishay NTCLE100E3','29049 07-May-2025','https://www.vishay.com/docs/29049/ntcle100.pdf')
adc=doc('adc','adc128s102-sep.pdf','TI ADC128S102-SEP','SNAS825A April 2022','https://www.ti.com/lit/ds/symlink/adc128s102-sep.pdf')
buck=doc('buck','tps7h4010-sep.pdf','TI TPS7H4010-SEP','SNVSBL0A December 2021','https://www.ti.com/lit/ds/symlink/tps7h4010-sep.pdf')
fpga=doc('fpga_package','polarfire-packaging.pdf','Microchip PolarFire Packaging','DS50003403H 2025','https://ww1.microchip.com/downloads/aemDocuments/documents/FPGA/ProductDocuments/PackagingSpecifications/polarfire_fpga_packaging_and_pin_descriptions_ug0722_v12.pdf')
board=doc('fpga_board','polarfire-board.pdf','Microchip PolarFire Board Design','DS50003612C 2026','https://ww1.microchip.com/downloads/aemDocuments/documents/FPGA/ProductDocuments/UserGuides/PolarFire_FPGA_Board_Design_UG0726_V11.pdf')
osc=doc('osc','sco105.pdf','SUNNY SCO-10 family','Undated; retrieved 2026-12-13','http://www.sunny.co.kr/html/goods_download.php?idx=45&download=1')
buffer=doc('clock_buffer','sn74lvc1g125.pdf','TI SN74LVC1G125','SCES223U August 2026','https://www.ti.com/lit/ds/symlink/sn74lvc1g125.pdf')
def source(d,p):return {'document_id':d,'page':p}
def fact(name,value,d,p,**extra):return {'name':name,'value':value,'source':source(d,p),**extra}
def pin(name,d,p,t='input'):return {'name':name,'type':t,'source':source(d,p)}
parts=[]
parts.append({'mpn':'NTCLE100E3103JB0','package':'RADIAL','reviewed':True,
 'review_note':'Two interchangeable terminals; schematic terminal numbers 1/2 are our convention, not vendor polarity markings.',
 'pins':{'1':pin('NTC_A',ntc,2,'passive'),'2':pin('NTC_B',ntc,2,'passive')},
 'facts':[fact('r25_ohm',10000,ntc,2),fact('r25_tolerance_pct',5,ntc,2),fact('beta25_85_k',3977,ntc,2),fact('beta_tolerance_pct',0.75,ntc,2),fact('operating_temperature_c',{'min':-40,'max':125},ntc,1),fact('dissipation_mw_per_k',7,ntc,1)],
 'limitations':['User retains this part: -55..-40 C is outside specified operation and requires measurement; no guaranteed accuracy there.']})
names=['CS','VA','AGND','IN0','IN1','IN2','IN3','IN4','IN5','IN6','IN7','DGND','VD','DIN','DOUT','SCLK']
parts.append({'mpn':'ADC128S102PWTSEP','package':'PW16','reviewed':True,'pins':{str(i):pin(n,adc,3,'power' if n in ('VA','VD','AGND','DGND') else 'output' if n=='DOUT' else 'input') for i,n in enumerate(names,1)},
 'facts':[fact('va_v',{'min':2.7,'max':5.25},adc,4),fact('vd_v',{'min':2.7,'max':'VA'},adc,4),fact('resolution_bits',12,adc,1),fact('va_decoupling_f',[1e-6,1e-7],adc,3),fact('vd_decoupling_f',[1e-7],adc,3),fact('throughput_sps',{'min':50000,'max':1000000},adc,1)],
 'limitations':['SAR source settling and sensor multiplexing require application-specific verification.']})
names={**{str(i):'SW' for i in range(1,6)},'6':'CBOOT','7':'VCC','8':'BIAS','9':'RT','10':'SS_TRK','11':'FB',**{str(i):'NC' for i in range(12,16)},'16':'PGOOD','17':'SYNC_MODE','18':'EN','19':'AGND',**{str(i):'PVIN' for i in range(20,23)},**{str(i):'PGND' for i in range(23,27)},**{str(i):'NC' for i in range(27,31)},'EP':'DAP'}
parts.append({'mpn':'TPS7H4010-SEP','package':'RNP30_EP','reviewed':True,'pins':{i:pin(n,buck,3 if i!='EP' and int(i)<=16 else 4,'output' if n=='PGOOD' else 'power' if n in ('SW','VCC','PVIN','PGND','AGND','DAP') else 'passive' if n=='NC' else 'input') for i,n in names.items()},
 'facts':[fact('input_voltage_v',{'min':3.5,'max':32},buck,7),fact('maximum_output_current_a',6,buck,1),fact('feedback_reference_v',1.006,buck,30),fact('bootstrap_capacitance_f',470e-9,buck,3),fact('vcc_capacitance_f',2.2e-6,buck,3),fact('default_switching_hz',500000,buck,30),fact('nc_ground_recommended',True,buck,3),fact('exposed_pad_ground_required',True,buck,4)],
 'limitations':['EP is a logical exposed-pad pin ID; PCB footprint pad mapping must be explicitly verified.','Inductor, effective output capacitance, loop response and thermal performance require verification at 5 V / 3.3 V / 3 A.']})
parts.append({'mpn':'MPF300T-FC484M','package':'FC484M','reviewed':False,'pins':{},
 'facts':[fact('package_exists','MPF300T/TS FC484M mechanical drawing',fpga,27),fact('required_rails','VDD, VDD18, VDD25 and bank/auxiliary supplies; 3.3 V alone is insufficient',board,3),fact('power_estimate_required',True,board,4)],
 'limitations':['Public FC484M BSDL obtained for MPF300TS. Exact MPF300T package pin assignment/bank/clock mapping still requires reconciliation; existing FCG484 records are not silently substituted.','Power current and decoupling depend on implemented logic and PCB.']})
parts.append({'mpn':'SCO105-20.000MHz','package':'SMD7050_4','reviewed':True,'pins':{'1':pin('OE_OR_NC',osc,2),'2':pin('GND',osc,1,'power'),'3':pin('OUT',osc,1,'output'),'4':pin('VDD',osc,1,'power')},
 'facts':[fact('family_voltage_options_v',[1.8,2.5,3.3,5.0],osc,1),fact('output_type','CMOS',osc,1),fact('pin1_options',['enable','NC'],osc,2),fact('family_operating_temperature_options_c',[{'min':0,'max':70},{'min':-20,'max':70},{'min':-40,'max':85}],osc,1),fact('decoupling_f',1e-7,osc,2)],
 'limitations':['20 MHz is requested by user. Exact supply, temperature, stability and OE ordering suffix must be confirmed; family data is not an exact orderable-part certificate.','5 V output must not connect directly to FPGA GPIO.']})
parts.append({'mpn':'SN74LVC1G125DBVR','package':'DBV5','reviewed':True,
 'pins':{str(i):pin(n,buffer,3,t) for i,n,t in [(1,'OE_N','input'),(2,'A','input'),(3,'GND','power'),(4,'Y','output'),(5,'VCC','power')]},
 'facts':[fact('input_voltage_v',{'min':0,'max':5.5},buffer,5),fact('supply_voltage_v',{'min':1.65,'max':5.5},buffer,5)],
 'limitations':['Added clock buffer is a catalog part, not a radiation-qualified substitute. Verify board environment and timing.']})
# Functional design ports only. These IDs are not package balls.
ports='CSN SCLK MOSI MISO CLK20 TCK TDO TMS TDI TRSTB DEVRST VDD VDD18 VDD25 VDDI3 GPIO3V3 AUX3V3 VSS'.split()
parts.append({'mpn':'POLARFIRE_LOGICAL_PORTS','package':'NO_FOOTPRINT','reviewed':True,
 'pins':{n:pin(n,board,17 if n in ('TCK','TDO','TMS','TDI','TRSTB') else 16 if n=='DEVRST' else 4,'passive') for n in ports},
 'limitations':['Logical interface contract only. SPI/clock are application signals. No package pin numbers or PCB mapping.']})
parts.append({'mpn':'HTST-105-01-L-DV-A','package':'JTAG_2X5','reviewed':True,
 'pins':{str(i):pin(n,board,17,'passive') for i,n in enumerate('TCK GND TDO PROG_MODE TMS VJTAG VPUMP TRST TDI GND'.split(),1)},
 'limitations':['Figure 1-6 JTAG programming, pins 4 and 7 isolated.']})
OUT.mkdir(parents=True,exist_ok=True)
for p in parts:
 names=[v['name'] for v in p['pins'].values()]
 for num,v in p['pins'].items():
  if names.count(v['name'])>1:
   v['datasheet_name']=v['name']
   v['name']+='_'+num
 s.put_part(p)
 (OUT/(p['mpn'].replace('.','_')+'.json')).write_text(json.dumps(p,indent=2,ensure_ascii=False),encoding='utf8')
(OUT/'sources.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf8')
print(json.dumps({'documents':len(manifest),'parts':[(p['mpn'],len(p['pins']),p['reviewed']) for p in parts]},ensure_ascii=False))
