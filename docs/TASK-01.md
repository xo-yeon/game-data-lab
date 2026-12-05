# TASK-01: 1단계 로컬 구현

## 목표
에디터에서 설정 → 버튼으로 하루 생성 → DB 저장 → 읽기 API로 가져오기. 로컬 SQLite에서 동작.

## 범위
1. `apps/api`: DESIGN의 1단계 표·마이그레이션, 생성기, API.md의 API
2. `apps/web`: 설정 에디터, world 생성, "하루 생성" 버튼, 사건 등록, 일별 지표 표·차트, 이벤트 미리보기
3. `.env.example`, 실행 방법을 README에 추가
4. 웹의 관리 요청은 서버 측에서 키를 붙인다(브라우저에 키 노출 금지). 로컬 전용이며 공개 배포 전 로그인 방식은 별도 결정.

## 범위 밖
배포, PostgreSQL 실연결, 예약 실행, 2단계 이후 영역, 외부 API(Steam 등), AI 모델, gameops-ai 수정.

## 완료 조건
- [ ] 같은 시드·설정으로 만든 두 world의 이벤트 내용이 같다(world ID 제외)
- [ ] 같은 날을 두 번 요청해도 이벤트 수가 늘지 않는다
- [ ] 모든 지갑에서 원장 정합성이 맞고 음수 잔액이 없다 (사건 미주입 시)
- [ ] 사건 3종이 데이터에 실제로 나타난다
- [ ] `after_seq`로 나눠 받은 결과가 누락·중복 없이 전체와 같다
- [ ] 읽기 키로 관리 API를 호출하면 거부된다
- [ ] 읽기 응답에 seed·config·incident가 없다
- [ ] `observations` 응답이 gameops-ai의 `foundation/schemas/observation_input.schema.json` 검증을 통과한다 (읽기만, 시험용 사본 허용)
- [ ] pytest, 타입 검사, `next build` 통과

## 보고
HANDOFF.md에 실행한 명령과 결과, 못 한 것, 설계에서 달라진 점을 적는다.
