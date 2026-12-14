# NTC PolarFire R4 검토용 회로

OrCAD X 26.1에서 BOARD_DRAFT 한 장으로 생성했다. 다중 페이지 R1/R2는 전원 연결 ID 검증에 실패해 사용하지 않는다. R4는 회로 연결 검토용이며 PCB 제작용이 아니다.

## 다시 실행

1. sources.json의 원본 7개를 runtime/ntc-design에 파일명 그대로 두고 프로젝트 루트에서 Python으로 scripts/import_ntc_project.py, scripts/build_ntc_sections.py를 순서대로 실행한다. 원문 개정 시 핀과 페이지 근거를 재검토한다.
2. Capture Command Window에서 source "절대경로/bridge.tcl"을 실행하고 같은 Python 환경에서 server.py를 stdio MCP로 시작한다.
3. circuit-sections.json의 name을 새 이름으로 바꾼 복사본을 circuit_validate, circuit_generate의 circuit으로 제공한다. 브리지는 기존 파일을 덮어쓰지 않는다.
4. capture_save, capture_reopen에 같은 name을 제공한다. 편집기를 먼저 닫고 미저장 변경이 없도록 한다. circuit_review에 같은 circuit과 checklist.json의 전체 객체, inspect_capture=true를 제공한다. 조회는 해당 세션에서 관리하는 DSN에 한한다. GUI 확인용 복사본을 수정해도 원본 조회에는 반영되지 않는다.

## 확인 범위

R4 실기 생성, 저장, 재열기에서 92개 인스턴스, 343핀과 52개 네트를 확인했다. 핀별 네트 이름과 표시값을 대조했고 각 이름에 서로 다른 단일 비영 ID가 있음을 별도로 확인했다. 자동 체크 23개 통과, 센서 범위 1개 실패, 수동 10개 미실행. 온라인 DRC에 PCB Footprint 누락이 남아 있다.

- X1은 MPF300T-FC484M의 기능 단자만 나타낸다. 실제 484볼 배정, 미사용 뱅크/XCVR, 전용 핀 종단, Libero 클록·SPI 핀 제약은 미완료다. MPF300TS BSDL과 FCG484 핀표를 그대로 적용하지 않았다.
- Microchip 보드 가이드 4, 16, 17쪽을 참조했다. 3.3 V PGOOD로 후속 3개 벅을 켜도록 제안했다. VCORE는 FB 직결 명목 1.006 V, VDD18과 VDD25는 7.87 kΩ 및 14.85 kΩ 상단, 10 kΩ 하단이다. FPGA 전류, 기동 파형, 레일별 디커플링 수량은 MPE 및 실측 필요. JTAG는 그림 1-6 기준이며 4, 7번은 개별 고립 네트다. TRSTB는 그림과 미사용 조건 표의 차이를 실제 프로그래머 구성에서 재확인한다.
- 5 V → 3.3 V는 22.8 kΩ/10 kΩ, 기준 1.006 V로 명목 3.29968 V. 500 kHz, 2.2 µH 가정에서 리플 약 1.02 A, 3 A 부하 피크 약 3.51 A. 정격, 포화전류, 유효 용량, 발열 및 안정도는 미검증이다.
- NTC와 ADC 모두 3.3 V 기준. 10 kΩ 바이어스로 25°C 명목 1.65 V. 100 Ω/1 µF 필터의 저온 정착과 측정 정확도는 실측 필요. −40°C 미만은 사용자가 실측 평가를 선택한 미보증 영역이다.
- SCO105는 5 V 옵션으로 가정했고 SN74LVC1G125DBVR을 3.3 V로 구동한다. 발진기 전원 및 OE 주문 코드 확인 전에는 전원을 인가하지 않는다.
