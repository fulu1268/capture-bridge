# Capture 17.2 Lite 회로 생성 검증

2026-12-09, 설치본 17.2-2016 S038에서 수행했다.

## 결과

| 항목 | 실제 실행과 결과 |
|---|---|
| 심볼 배치 | Capture 명령 창에서 place.tcl 실행. analog.olb의 R 두 개 배치 후 R1, R2로 참조번호 지정 |
| 배선 | PlaceWire 2.3 2.1 3.9 2.1 실행. R1.2와 R2.1 연결, MCP_TEST 넷 별칭 배치 |
| 저장 | Capture 툴바 Save 실행. DESIGN1.DSN이 9,728바이트에서 12,800바이트로 변경 |
| 재열기 | Capture를 종료하고 새 프로세스로 저장된 DESIGN1.DSN을 열었음 |
| 연결 검증 | reopen-check.tcl로 저장된 설계의 핀 좌표·넷과 와이어 수를 검사. reopened.txt에 PASS 기록 |
| 시각 검토 | 다시 연 PAGE1에서 R1, R2 각각 1k, 두 저항 사이 MCP_TEST 와이어, 바깥쪽 두 핀 미연결 상태 확인 |

검증된 연결은 다음과 같다.

```text
R1.1  UNCONNECTED
R1.2  MCP_TEST
R2.1  MCP_TEST
R2.2  UNCONNECTED
와이어 수 1
```

## 확인된 제약

- 이번 배치·배선은 Capture 명령 창에서 Tcl 스크립트로 수행했다. 기존 MCP 도구는 capture_status만 제공하며, 네 작업 모두를 MCP 호출로 수행한 검증은 아니다.
- 이 Lite 세션에서는 문서에 있는 DboSession_SaveDesign 함수와 세션 객체의 SaveDesign 메서드가 모두 제공되지 않았다. 저장은 UI Save 버튼으로 성공했다. wired.txt와 saved.txt는 해당 API 실패를 기록한 중간 결과이며, 실제 재열기 최종 결과는 reopened.txt다.
- API가 노출되지 않은 원인은 미확인이다. Lite 라이선스 제한 때문이라고 확정할 수 없다. Capture는 Tcl 저장 API를 문서화하고 있으며, Tcl의 `Menu "File::Save"`로 저장 메뉴를 실행하는 경로도 있다. 이 메뉴 명령의 현재 설치본 동작은 아직 검증하지 않았다.
- pin.GetHotSpot은 심볼 내부 좌표다. 실제 배선에는 GetOffsetHotSpot으로 얻은 회로도 좌표를 사용했다. DB 좌표 100이 이번 인치 기반 명령 좌표 1.0에 해당했다.
- 새 Capture 프로세스로 재시작했으므로 이전에 수동 로드한 TCP 브리지는 종료됐다. 이 검증에서 자동 로드 설정은 추가하지 않았다.
- 두 저항과 한 연결선으로 이루어진 연결 보존 실험이다. 전원 회로 검증, ERC, 시뮬레이션은 실행하지 않았다.

## 근거

- 설치본 OrCAD_Capture_TclTk_Extensions.pdf 116–117쪽의 PlacePart, PlaceWire, PlaceNetAlias
- 같은 문서의 DboPartInst, DboPortInst, DboPage, DboSession API
- 설치본 tclscripts/capCustomSamples/capCommServerMethods.tcl
- placement.txt, named.txt, wired.txt, saved.txt, reopened.txt

place.tcl은 빈 시험 페이지에서만 실행할 수 있다. wire-and-save.tcl과 save.tcl은 저장 API 탐색용 실험 파일이며 이 Lite 설치본에서 저장에 실패한다. 기존 파일에 반복 배선을 추가하지 않도록 재실행에 주의한다.
