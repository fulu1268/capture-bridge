"""Build the verified component sections; unresolved FPGA is explicitly excluded."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from circuit import validate_circuit
from knowledge import KnowledgeStore
B=Path(__file__).resolve().parents[1]
O=B/'examples/ntc-fpga'
components=[]
def ic(ref,mpn,pkg,page,x,y,nets):
    components.append(dict(ref=ref,kind='IC',mpn=mpn,package=pkg,value=mpn,page=page,x=x,y=y,connections=nets))
def passive(ref,kind,value,si,page,x,y,a,b):
    components.append(dict(ref=ref,kind=kind,value=value,value_si=si,page=page,x=x,y=y,connections={'1':a,'2':b}))
p='P01_3V3_BUCK'
n={str(i):'BUCK_SW' for i in range(1,6)}
n.update({'6':'BUCK_BOOT','7':'BUCK_VCC','8':'GND','9':'BUCK_RT','10':'BUCK_SS','11':'BUCK_FB','16':'P3V3_PGOOD','17':'P3V3','18':'BUCK_EN','19':'GND','EP':'GND'})
n.update({str(i):'P5V_IN' for i in range(20,23)})
n.update({str(i):'GND' for i in [12,13,14,15,23,24,25,26,27,28,29,30]})
ic('U1','TPS7H4010-SEP','RNP30_EP',p,400,200,n)
for args in [
 ('L1','L','2.2u',2.2e-6,900,200,'BUCK_SW','P3V3'),
 ('R1','R','22.8k',22800,900,400,'P3V3','BUCK_FB'),
 ('R2','R','10k',10000,1200,400,'BUCK_FB','GND'),
 ('R3','R','78.7k',78700,900,600,'BUCK_RT','GND'),
 ('R4','R','100k',100000,1200,600,'P5V_IN','BUCK_EN'),
 ('R5','R','100k',100000,1500,600,'P3V3','P3V3_PGOOD'),
 ('C1','C','470n',470e-9,900,800,'BUCK_BOOT','BUCK_SW'),
 ('C2','C','2.2u',2.2e-6,1200,800,'BUCK_VCC','GND'),
 ('C3','C','22n',22e-9,1500,800,'BUCK_SS','GND'),
 ('C4','C','10u',10e-6,400,800,'P5V_IN','GND'),
 ('C5','C','10u',10e-6,650,800,'P5V_IN','GND'),
 ('C6','C','470n',470e-9,400,1000,'P5V_IN','GND'),
 ('C7','C','22u',22e-6,900,1000,'P3V3','GND'),
 ('C8','C','22u',22e-6,1200,1000,'P3V3','GND'),
 ('C9','C','22u',22e-6,1500,1000,'P3V3','GND'),
 ('C10','C','22u',22e-6,1800,1000,'P3V3','GND'),
 ('C11','C','100n',100e-9,1800,800,'P3V3','GND')]:
    r,k,v,si,x,y,a,b=args; passive(r,k,v,si,p,x,y,a,b)
p='P02_NTC_ADC'
ic('U2','ADC128S102PWTSEP','PW16',p,1000,250,{'1':'ADC_CS_N','2':'P3V3','3':'GND','4':'NTC_ADC','5':'GND','6':'GND','7':'GND','8':'GND','9':'GND','10':'GND','11':'GND','12':'GND','13':'P3V3','14':'ADC_MOSI','15':'ADC_MISO','16':'ADC_SCLK'})
ic('TH1','NTCLE100E3103JB0','RADIAL',p,400,450,{'1':'NTC_SENSE','2':'GND'})
for args in [('R6','R','10k',10000,400,200,'P3V3','NTC_SENSE'),('R7','R','100',100,700,200,'NTC_SENSE','NTC_ADC'),('C12','C','1u',1e-6,700,600,'NTC_ADC','GND'),('C13','C','1u',1e-6,1000,600,'P3V3','GND'),('C14','C','100n',100e-9,1300,600,'P3V3','GND'),('C15','C','100n',100e-9,1600,600,'P3V3','GND'),('R8','R','10k',10000,1600,200,'P3V3','ADC_CS_N'),('R9','R','10k',10000,1600,400,'ADC_SCLK','GND')]:
    r,k,v,si,x,y,a,b=args; passive(r,k,v,si,p,x,y,a,b)
p='P03_CLOCK_DRAFT'
ic('Y1','SCO105-20.000MHz','SMD7050_4',p,400,200,{'1':'OSC_ENABLE','2':'GND','3':'CLK20M_RAW','4':'P5V_IN'})
ic('U3','SN74LVC1G125DBVR','DBV5',p,1000,200,{'1':'GND','2':'CLK20M_RAW','3':'GND','4':'CLK20M_BUFFER','5':'P3V3'})
for args in [('R10','R','10k',10000,400,500,'P5V_IN','OSC_ENABLE'),('R11','R','33',33,1400,200,'CLK20M_BUFFER','CLK20M_FPGA'),('C16','C','100n',100e-9,700,500,'P5V_IN','GND'),('C17','C','100n',100e-9,1000,500,'P3V3','GND')]:
    r,k,v,si,x,y,a,b=args; passive(r,k,v,si,p,x,y,a,b)
# One sheet avoids relying on implicit off-page aliases.
from copy import deepcopy
p='BOARD_DRAFT'
base=components[:18]
for idx,(rail,rt) in enumerate([('P3V3',22800),('VDD18',7870),('VDD25',14850),('VCORE',0)]):
    group=base if not idx else deepcopy(base)
    for j,c in enumerate(group):
        if idx:
            # Preserve the P3V3 PGOOD pull-up as the shared enable source.
            if j==5 or (idx==3 and j==3): continue
            c['ref']='U'+str(idx+3) if j==0 else c['ref'][0]+str(20*idx+int(c['ref'][1:]))
            def remap(n):
                if n=='P3V3': return rail
                if n=='BUCK_EN': return 'P3V3_PGOOD'
                if n=='P3V3_PGOOD': return rail+'_PG'
                if n=='BUCK_FB' and idx==3: return rail
                return n.replace('BUCK_',rail+'_')
            c['connections']={k:remap(v) for k,v in c['connections'].items()}
            if j==0: c['connections']['17']='GND'
            if j==2:
                if idx==3: continue
                c.update(value=str(rt),value_si=rt)
            components.append(c)
        x0=180+idx%2*1300
        y0=140+idx//2*720
        c.update(page=p,x=x0 if j==0 else x0+340+((j-1)%4)*220,y=y0 if j==0 else y0+((j-1)//4)*130)
for i,c in enumerate(components[18:34]):
    c.update(page=p,x=180+(i%5)*320,y=1620+(i//5)*240)
ic('X1','POLARFIRE_LOGICAL_PORTS','NO_FOOTPRINT',p,1850,1620,dict(zip(
 'CSN SCLK MOSI MISO CLK20 TCK TDO TMS TDI TRSTB DEVRST VDD VDD18 VDD25 VDDI3 GPIO3V3 AUX3V3 VSS'.split(),
 'ADC_CS_N ADC_SCLK ADC_MOSI ADC_MISO CLK20M_FPGA J_TCK J_TDO J_TMS J_TDI J_TRSTB DEVRST_N VCORE VDD18 VDD25 P3V3 P3V3 P3V3 GND'.split(),strict=True)))
components[-1]['value']='MPF300T-FC484M PORTS ONLY'
ic('J1','HTST-105-01-L-DV-A','JTAG_2X5',p,2300,1620,{str(i):n for i,n in enumerate('J_TCK GND J_TDO NC_J1_4 J_TMS P3V3 NC_J1_7 J_TRSTB J_TDI GND'.split(),1)})
for i,(a,b) in enumerate([('J_TCK','GND'),('J_TRSTB','GND'),('P3V3','DEVRST_N')]):
    passive('R'+str(90+i),'R','1k',1000,p,1850+i*270,2010,a,b)
for i,rail in enumerate(['VCORE','VDD18','VDD25','P3V3']):
    passive('C'+str(90+i),'C','100n',1e-7,p,1700+i*240,2310,rail,'GND')
spec={'name':'NTC_POLARFIRE_PORTS_R4','status':'PARTIAL_NOT_FOR_FABRICATION',
 'requirements':{'sensor_c':[-55,125],'p3v3_max_a':3,'input_v_nominal':5,'clock_hz':20000000},
 'omissions':['X1 is a logical port block only. FC484M ball mapping, unused banks, XCVR, dedicated straps, final decoupling and current sizing remain open.'],
 'assumptions':['SCO105 configured as 5 V pending exact order-code confirmation. No fabrication until confirmed.','3.3 V rail is also ADC reference and NTC bias.','ADC IN1..IN7 grounded; only IN0 measured.','100 ohm / 1 uF ADC input reservoir is provisional; sampling/settling validation required.'],
 'components':components}
validate_circuit(spec,KnowledgeStore(B/'runtime/knowledge.sqlite3').get_part)
checks=[]
def check(id,title,kind,**kw): checks.append(dict(id=id,title=title,kind=kind,**kw))
check('actual_nets','실제 Capture 핀 연결 일치','connectivity')
check('actual_values','실제 Capture 부품값 일치','capture_values')
check('sensor_temperature','NTC 요구 온도 범위 보증','temperature',ref='TH1',min_c=-55,max_c=125,accepted_exception='사용자 지정 NTC 유지; -55..-40 C는 미보증·실측 평가')
for ref in ['U1','U2','TH1','U3']:
 check('part_'+ref,ref+' 출처 기반 핀 검토','part_reviewed',ref=ref)
check('feedback','3.3 V 피드백 분압 및 토폴로지','divider',top='R1',bottom='R2',output_net='P3V3',feedback_net='BUCK_FB',ground_net='GND',reference_v=1.006,target_v=3.3,relative_tolerance=0.005)
for ref,pin,net in [('U1','EP','GND'),('U2','2','P3V3'),('U2','13','P3V3'),('U2','4','NTC_ADC'),('U3','2','CLK20M_RAW'),('U3','5','P3V3')]:
 check(ref+'_'+pin,ref+'.'+pin+' 연결','pin_net',ref=ref,pin=pin,net=net)
for ref,pin,net in [('X1','VDD','VCORE'),('X1','VDD18','VDD18'),('X1','VDD25','VDD25'),('X1','VDDI3','P3V3'),('X1','CLK20','CLK20M_FPGA'),('J1','6','P3V3'),('U4','18','P3V3_PGOOD'),('U5','18','P3V3_PGOOD'),('U6','18','P3V3_PGOOD'),('U6','11','VCORE')]:
 check(ref+'_'+pin,ref+'.'+pin+' 연결','pin_net',ref=ref,pin=pin,net=net)
for id,title in [('fpga_complete','FPGA 484핀·전원·클록 핀·JTAG 전체 연결 완료'),('power_estimate','FPGA 전원 용량/MPE 및 VDDI3 선행 시퀀스'),('osc_order','SCO105 정확한 전압·OE·온도 주문 코드 확인'),('ntc_calibration','목표 정확도, NTC 공차·자기발열·-55 C 실측'),('adc_settling','SPI 속도 및 SAR 정착·필터·노이즈 검증'),('buck_3a','5 V 공차/3 A 부하·루프 안정도·열·과도응답'),('inductor_rating','인덕터 포화전류가 IC 전류제한 최대값보다 큰지 검증'),('capacitor_rating','정격·DC 바이어스 유효용량·ESR 확인'),('pcb','풋프린트 EP 매핑·배치·ERC 및 PCB 검토'),('board_environment','센서와 별개로 보드 온도/방사선 요건 확정')]:
 check(id,title,'manual')
(O/'circuit-sections.json').write_text(json.dumps(spec,indent=2,ensure_ascii=False),encoding='utf8')
(O/'checklist.json').write_text(json.dumps({'checks':checks},indent=2,ensure_ascii=False),encoding='utf8')
print(json.dumps({'components':len(components),'pages':sorted({c['page'] for c in components}),'checks':len(checks)}))
