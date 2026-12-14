# Capture Bridge

OrCAD Capture 내부 Tcl과 Python MCP를 연결하는 실험 프로젝트입니다.

데이터시트 PDF를 SQLite에 등록하고 출처를 검토한 핀 정보로 회로를 생성합니다. Capture에서 저장·재열기 후 실제 연결과 표시값을 체크리스트로 검토합니다. Tcl 브리지는 로컬 127.0.0.1 포트 47821에서 JSON 요청을 받습니다.

[NTC 및 PolarFire R4 예제](examples/ntc-fpga/README.md)에서 DB 구성과 MCP 호출 순서를 확인하세요. FPGA는 기능 단자만 표시하며 실제 484볼 매핑과 PCB 풋프린트는 미완료입니다. 단일 페이지 R4를 사용하세요. 다중 페이지 전원 연결은 검증을 통과하지 못했습니다.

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
