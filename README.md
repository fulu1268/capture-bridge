# Capture Bridge

OrCAD Capture 내부 Tcl과 Python MCP를 연결하는 실험 프로젝트입니다.

데이터시트 PDF를 SQLite에 등록하고 출처를 검토한 핀 정보로 회로를 생성합니다. Capture에서 저장·재열기 후 실제 연결과 표시값을 체크리스트로 검토합니다. Tcl 브리지는 로컬 127.0.0.1 포트 47821에서 JSON 요청을 받습니다.

[NTC 및 PolarFire R4 예제](examples/ntc-fpga/README.md)에서 DB 구성과 MCP 호출 순서를 확인하세요. FPGA는 기능 단자만 표시하며 실제 484볼 매핑과 PCB 풋프린트는 미완료입니다. 단일 페이지 R4를 사용하세요. 이전 R1/R2 전원 연결은 미검증 상태입니다. 새 다중 페이지 시험 결과는 아래에 기록했습니다.

## 실행 환경

- Windows와 설치된 OrCAD Capture
- Python 3.10 이상과 MCP Python SDK
- R4 검증 환경은 OrCAD X Professional Plus 26.1-2026-P001과 Tcl 8.6.5입니다.

## 시작하기

저장소를 예시 위치 `C:/work/capture-bridge`에 복제한 경우 아래 순서로 실행합니다. 경로는 실제 복제 위치에 맞춰 변경하세요.

```powershell
git clone --branch codex/orcad-x-26.1 https://github.com/fulu1268/capture-bridge.git C:/work/capture-bridge
cd C:/work/capture-bridge
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

Capture의 View → Command Window에서 브리지를 로드합니다.

```tcl
source {C:/work/capture-bridge/bridge.tcl}
```

연결을 검사합니다.

```powershell
.venv/Scripts/python.exe server.py --probe
```

정상 응답의 `capture_session_available`은 `True`입니다. Capture 세션 유무 확인만으로 설계 읽기·쓰기 성공을 보장할 수는 없습니다.

## MCP 클라이언트 연결

클라이언트의 stdio MCP 설정에 다음 실행 파일과 인수를 지정합니다.

```json
{
  "mcpServers": {
    "capture-bridge": {
      "command": "C:/work/capture-bridge/.venv/Scripts/python.exe",
      "args": ["C:/work/capture-bridge/server.py"]
    }
  }
}
```

`--probe` 없이 실행하면 stdio MCP 서버가 시작됩니다. 브리지는 Capture를 종료하면 사라지므로 재시작 후 다시 로드해야 합니다. 17.2와 X를 동시에 실행할 때는 같은 포트 사용에 유의하세요.

브리지 종료 명령입니다.

```tcl
close $::capture_bridge::listener
unset ::capture_bridge::listener
```

## OrCAD X 26.1 회로 작업 도구

프로토콜 3에서는 MCP 도구 30개를 제공합니다. `bridge.tcl`, `hierarchy.tcl`, `routing.tcl`을 같은 폴더에 두고 Python 서버와 함께 갱신하세요. [프로젝트용 설계 Skill](.agents/skills/orcad-capture/SKILL.md)에 호출 순서와 결과 판정 기준을 정리했습니다.

| 도구 | 동작 및 범위 |
|---|---|
| `capture_status`, `capture_capabilities` | 연결 상태, Tcl 명령 존재 여부, 설치 폴더의 기본 및 pspice OLB 목록 확인. 명령 존재 여부만으로 동작을 보장하지 않습니다. |
| `capture_library_search` | 목록에 있는 OLB에서 패키지 이름 부분 검색. 예를 들어 library에 `pspice/analog.olb`, query에 `R`을 지정합니다. 정확한 패키지 이름과 장치 번호로 배치합니다. |
| `capture_library_part` | OLB 심볼의 unit, 핀 번호, 핀 이름, 숨은 전원 핀 정보를 조회합니다. |
| `capture_list_designs`, `capture_edit_copy` | 저장된 DSN을 나열하고 일반 SCHEMATIC1 설계의 복사본에서 고유 참조명의 값과 풋프린트를 변경합니다. |
| `capture_netlist`, `capture_flat_nets` | 페이지별 핀 목록과 Capture가 계산한 전체 네트를 반환합니다. complete가 거짓이면 missing, unexpected, duplicate_labels를 검토하세요. |
| `circuit_layout`, `circuit_compose` | 고정 좌표를 보존하며 빈 좌표를 채우고 반복 블록의 포트와 내부 신호를 분리합니다. |
| `circuit_partition`, `circuit_expand_buses` | 대형 IC를 같은 Capture 패키지에 속하는 여러 유닛으로 나누고 버스 인덱스를 핀별 네트로 확장합니다. |
| `circuit_erc` | 페이지별로 출력 충돌, NC 연결, 핀 하나뿐인 네트, 입력만 있는 네트와 미확인 핀 유형을 점검합니다. |
| `capture_drc` | 활성 프로젝트의 Online DRC 전기·물리 오류 및 경고 수를 조회합니다. expected_design에 확장자를 뺀 DSN 이름을 지정합니다. rerun=true는 기존 Online DRC 결과를 지우고 갱신합니다. |
| `capture_active_page` | Capture에서 회로도 캔버스를 클릭한 후 현재 페이지의 부품, 좌표, 값, 풋프린트, 핀, 네트와 배선 수를 읽습니다. |
| `capture_export`, `capture_audit` | name 생략 시 현재 페이지, 지정 시 이번 세션에서 관리하는 설계를 읽습니다. 인스턴스별 BOM과 핀 표를 JSON으로 반환하거나 빈 풋프린트와 네트명이 없는 핀을 찾습니다. 의도적인 미연결도 표시될 수 있습니다. |
| `circuit_validate`, `circuit_revise` | 원본 JSON을 검증하고 변경본을 별도 이름으로 준비합니다. 기존 DSN에 직접 쓰지 않습니다. |
| `circuit_generate`, `capture_verify` | 새 DSN 생성 후 재열기와 대조 또는 기존 관리 설계 재검사. 핀 연결, 페이지, 좌표, 값, 명시한 풋프린트를 비교합니다. |
| `capture_inspect`, `capture_save`, `capture_reopen` | 현재 브리지 세션에서 생성한 설계를 조회, 저장, 재열기합니다. |
| `circuit_review` | 체크리스트 기반 검토 보고서를 생성합니다. |
| `datasheet_import`, `knowledge_search`, `knowledge_page`, `part_register`, `part_get` | 데이터시트 및 부품 근거를 관리합니다. |

### 원본 보존 편집

원본 회로 JSON을 `circuit_revise`의 circuit으로 전달하고 new_name에 사용하지 않은 설계명을 지정합니다. edits의 예시는 다음과 같습니다.

```json
[
  {"op":"move","ref":"C1","x":700,"y":400},
  {"op":"set_value","ref":"R1","value":"22k"},
  {"op":"set_footprint","ref":"R1","footprint":"RES_0603"},
  {"op":"rename_net","old":"OUT","new":"SENSE"}
]
```

`add`, `delete`, `replace`, `connect`도 지원합니다. 변경본을 확인하고 `circuit_generate`에 전달합니다. 값 변경 시 기존 value_si를 제거하므로 계산에 필요한 SI 값도 검토하세요. 기존 페이지 조회 결과에는 부품 DB 키 등 생성에 필요한 정보가 빠질 수 있으므로 원본 JSON을 따로 보관하세요.

### 설계 예제

- [기존 OLB와 복사본 편집](scripts/verify_design.py)에서 `kind="OLB"`, library, symbol, unit 지정법을 확인하세요. 핀은 실제 라이브러리에서 다시 확인합니다. 0부터 시작하는 unit을 사용합니다. `capture_edit_copy`의 source와 new_name은 runtime/designs 내부의 확장자를 뺀 이름입니다. 변경 예시는 `[{"ref":"R1","value":"33k","footprint":"RES_0603"}]`입니다. 편집기에 저장하지 않은 내용은 반영되지 않습니다.
- [계층 설계](scripts/verify_hierarchy.py)에서 `circuit_compose`로 회로를 조립하고 `hierarchical=true`를 설정합니다. 실제 상위 블록과 하위 회로 한 단계가 만들어집니다. 2~16개 하위 페이지와 페이지당 1~16개 공유 네트를 지원합니다. 더 깊은 중첩은 해당 페이지 안에 펼칩니다. 공유 네트에는 양방향 포트를 사용합니다.
- [다중 페이지](scripts/verify_pages.py)에서는 서로 다른 페이지의 같은 이름을 Off-Page로 연결합니다. 26.1에서 최초 로드 시 일부 페이지 네트 ID가 0일 수 있습니다. 새 설계에서만 한 번 Expand 후 저장하고 다시 읽습니다. 코드 1021 또는 1022는 warnings에 남깁니다. 각 핀의 네트, ID와 Flat Net까지 대조하세요.
- [버스와 직접 배선](scripts/verify_workflow.py)에서 bus_trunks로 실제 버스와 Bus Entry를 생성합니다. 세로 버스 하나당 2~64비트입니다. join_stubs는 가로로 마주 보는 기본 저항의 2번과 1번 핀이 동일 네트이고 중간에 다른 부품이 없을 때 연결합니다. 기본 동작은 라벨이 있는 짧은 배선을 사용합니다.
- [일반 부품 배선](scripts/verify_routing.py)은 route_pairs=true로 같은 페이지에서 단자가 두 개뿐인 네트에 직각 경로를 찾습니다. 심볼 외곽, 다른 배선과 버스를 피하고 2회까지 꺾습니다. routed는 직접 배선한 네트, label_only는 경로를 찾지 못한 후보입니다. 동시에 256쌍까지 처리하며 hierarchical 또는 join_stubs와 함께 사용할 수 없습니다. 텍스트 겹침은 화면에서 검토하세요.
- [멀티파트와 합성 484핀 시험](scripts/verify_sections.py)은 74132의 A~D 유닛 배치와 합성 484핀의 U1A~U1H 분할을 검증합니다. 합성 데이터는 부품 DB에 저장하지 않습니다. capture_export의 bom은 심볼 단위, physical_bom은 물리 참조명 단위입니다. 같은 Capture 패키지에 저장되더라도 실제 FPGA 핀 번호와 PCB 풋프린트는 별도 검증이 필요합니다.

### Online DRC

Capture에서 검사할 프로젝트를 열고 DSN 기본 이름을 정확히 지정하세요. 예를 들어 `capture_drc(expected_design="NTC_R4_VIEW", rerun=True)`로 재실행합니다. rerun을 생략하면 현재 결과만 읽습니다. 비활성화 상태는 NOT_RUN, 집계가 불안정하면 UNCONFIRMED입니다. 현재 규칙에서 보고된 결과만 읽으므로 NO_REPORTED_ISSUES도 제작 승인으로 해석할 수 없습니다. 세부 메시지와 위치는 Capture의 Online DRCs 창에서 확인하세요. 프로젝트 관리자에 열려 있지 않은 생성 DSN에는 이 검사를 적용할 수 없습니다.

체크리스트의 `capture_readback`은 실제 회로를 사양과 대조하고, `footprints`는 누락과 지정값 불일치를 검사합니다. 두 항목은 inspect_capture=true가 필요합니다. `erc`는 사양의 핀 유형을 검사하며 미확정 사항은 NOT_RUN으로 남깁니다.

### 검증 재현

[26.1 실행 결과와 제약](verification-26.1.md)을 먼저 확인하세요.

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests
.venv/Scripts/python.exe scripts/verify_workflow.py --active
.venv/Scripts/python.exe scripts/verify_workflow.py
.venv/Scripts/python.exe scripts/verify_design.py
.venv/Scripts/python.exe scripts/verify_sections.py
.venv/Scripts/python.exe scripts/verify_pages.py
.venv/Scripts/python.exe scripts/verify_hierarchy.py
.venv/Scripts/python.exe scripts/verify_routing.py
```

두 번째 명령은 회로도 캔버스에 포커스가 필요합니다. 보고된 누락이 있어도 조회 결과 간 일치 여부가 확인되면 정상 종료합니다. 세 번째부터는 회로도 편집 탭을 닫고 실행하세요. 각 스크립트는 새 이름으로 테스트 DSN을 runtime/designs에 남깁니다.

생성 한도는 부품 100개, 합성 심볼당 2~64핀입니다. 자동 배치의 OLB 외곽은 추정치입니다. PCB 패키지 매핑과 전기적 적합성은 별도 검토하세요. 생성 실패 시 불완전한 설계를 재사용하지 마세요. 로컬 포트는 인증이 없으므로 신뢰할 수 있는 사용자 환경에서만 실행하세요.

## 이전 Capture CIS Lite 17.2 실험 기록

[verification-20261209/RESULT.md](verification-20261209/RESULT.md)에 실제 실행 결과를 기록했습니다.

- Tcl로 저항 R1·R2를 배치하고 R1.2와 R2.1을 MCP_TEST 넷으로 연결했습니다.
- GUI 저장 후 새 Capture 프로세스에서 다시 열어 핀별 연결과 와이어 1개를 검증했습니다.
- 배치·배선 기능은 별도 Tcl 실험 스크립트이며 당시 MCP 도구에는 연결하지 않았습니다.
- 시험 세션에서 DB 저장 API가 노출되지 않았습니다. 원인은 미확인이며 Lite 제한이라고 확정하지 않았습니다.
- `wire-and-save.tcl`과 `save.tcl`은 실패한 저장 API 탐색도 포함합니다. `reopened.txt`가 최종 연결 검증 결과입니다.

재현하려면 Capture에서 `verification-20261209`를 폴더로 선택해 빈 Design을 생성합니다. 기본 SCHEMATIC1/PAGE1 페이지에서 `place.tcl`, `name-and-inspect.tcl`, `wire-and-save.tcl`을 순서대로 source하고, GUI로 저장합니다. 새 Capture 프로세스에서 DESIGN1.DSN을 연 뒤 `reopen-check.tcl`을 source합니다. 스크립트의 라이브러리 경로는 설치 위치에 맞춰 변경해야 합니다. 결과 텍스트는 실행 시 갱신됩니다.

Tcl 명령 창에 한글 경로를 직접 입력하면 17.2에서 인코딩 문제가 발생할 수 있습니다. ASCII 경로를 쓰거나 큰따옴표 문자열 안에 Unicode 이스케이프를 사용하세요.

이 저장소에는 소스와 텍스트 검증 기록을 게시했습니다. 회로 바이너리와 Cadence 라이브러리는 각자 설치 환경에서 생성·사용합니다.
