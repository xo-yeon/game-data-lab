# TASK-01: 게임 데이터 전체 로컬 구현

## 목표
에디터에서 설정 → 버튼으로 하루 생성 → DB 저장 → 읽기 API로 가져오기. 로컬 PostgreSQL에서 동작.

## 범위
M1 → M2 → M3 → M4 순서. 마일스톤마다 검증하고 HANDOFF.md에 기록한 뒤 사용자에게 알리고 다음으로 간다.

1. `apps/api`: DESIGN의 M1~M4 표·마이그레이션, 생성기, API.md의 API
2. `apps/web`: 설정 에디터, world 생성, "하루 생성" 버튼, 사건 등록, 일별 지표 표·차트, 이벤트 미리보기
3. `.env.example`, 실행 방법을 README에 추가
4. 웹의 관리 요청은 서버 측에서 키를 붙인다(브라우저에 키 노출 금지). 로컬 전용이며 공개 배포 전 로그인 방식은 별도 결정.

## 범위 밖
배포, 클라우드 PostgreSQL 실연결, 예약 실행, BioGuard·의료 데이터, 외부 API(Steam 등), AI 모델, gameops-ai 수정.

## 완료 조건
- [x] 같은 시드·설정으로 만든 두 world의 이벤트 내용이 같다(world ID 제외)
- [x] 같은 날을 두 번 요청해도 이벤트 수가 늘지 않는다
- [x] 모든 지갑에서 원장 정합성이 맞고 음수 잔액이 없다 (사건 미주입 시)
- [x] DESIGN의 모든 사건이 데이터에 실제로 나타난다
- [x] 모든 영역의 데이터가 생성되고 읽기 API로 조회된다
- [x] 영역 간 참조 ID가 모두 존재한다 (고아 참조 0)
- [x] 가챠 결과 분포가 확률 표와 맞는다 (사건 미주입 시, 허용 오차 명시)
- [x] 세계관 관계마다 근거 단락이 있고, 의도한 사건 외 충돌이 없다
- [x] `after_seq`로 나눠 받은 결과가 누락·중복 없이 전체와 같다
- [x] 읽기 키로 관리 API를 호출하면 거부된다
- [x] 읽기 응답에 seed·config·incident가 없다
- [x] `observations` 응답이 gameops-ai의 `foundation/schemas/observation_input.schema.json` 검증을 통과한다 (읽기만, 시험용 사본 허용)
- [x] pytest, 타입 검사, `next build` 통과

## 보고
HANDOFF.md에 실행한 명령과 결과, 못 한 것, 설계에서 달라진 점을 적는다.
