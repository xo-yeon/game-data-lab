# 인수인계

## 현재 (2026-12-05)
- **[docs/TASK-01.md](docs/TASK-01.md) (M1 + M2 + M3 + M4 전체) 로컬 구현 및 검증 완료.**
- **설계 변경(사용자 승인)**: 로컬 개발 DB를 SQLite 대신 **로컬 PostgreSQL 17(Homebrew)**로 사용([docs/DESIGN.md](docs/DESIGN.md), [docs/TASK-01.md](docs/TASK-01.md) 반영). SQLAlchemy 2.0 + Alembic 표준 SQL 유지(SQLite 이식성 테스트도 통과).
- **문서 반영**:
  - [docs/DESIGN.md](docs/DESIGN.md): M2(15개)·M3(5개)·M4(8개) 테이블 스키마 확정 기록(M1 7개 포함 총 35개 도메인 테이블).
  - [docs/API.md](docs/API.md): `/worlds/{id}/admin`(관리 전용), `/observations` 범위 상한(31일 / 100,000건), M2~M4 전체 읽기 경로 반영.
  - [README.md](README.md): 로컬 PostgreSQL 17 + FastAPI + Next.js 실행 및 검증 방법 추가.
  - [.env.example](.env.example): 환경 변수 이름만 기재(비밀값·DB 주소 미포함).

## M4 수행 내용
- **DB 및 마이그레이션**:
  - `apps/api/alembic/versions/0004_m4_qa.py`: 8개 테이블(`builds`, `test_cases`, `test_runs`, `api_requests`, `spans`, `logs`, `service_incidents`, `recovery_actions`).
  - `0005_lore_passage_integrity` 포함 개발 DB(`game_data_lab`) 및 테스트 DB(`game_data_lab_test`) 모두 `head` 적용 완료.
- **품질·장애 엔진 (`apps/api/src/gdl/qa_engine.py`, 생성기 버전 `m4-1.0`)**:
  - M2 `patches`와 연결된 `builds`(`game_version`, `patch_id`), 테스트 사례 10종(`TC-001`~`TC-010`) 및 일별 `test_runs`, 익명(`user_id=None`)·인증 HTTP `api_requests` + `spans`(root/child) + `logs` (`trace_id` 연결) + `events(api_request)` 생성.
  - 관측 장애 접수 `service_incidents`(주입 정답 `incidents`와 완전 분리, `INC-*` 및 정답 원인명 미포함) + 대응/롤백 `recovery_actions`.
  - M4 사건 5종 구현: `api_5xx`, `timeout`, `duplicate_request`, `regression_after_patch`(빌드 롤백 + 치명 테스트 실패 + `sev1` 장애), `flaky_test`.
  - **영역 간 연쇄 반응**: `regression_after_patch`/`api_5xx`/`timeout` 발생 시 M4 오류 증가 → M2 `tickets` 증가·`reviews` 평점 하락 → M1 `dau`/`sessions` 감소까지 다중 영역에 연동.
- **M4 읽기 API (`apps/api/src/gdl/main.py`) & 웹 UI (`apps/web`)**:
  - 커서 페이지네이션 8개 경로(`/builds`, `/test-cases`, `/test-runs`, `/api-requests`, `/logs`, `/traces`, `/service-incidents`, `/recovery-actions`).
  - 웹 에디터에 `m4_qa` 토글, M1~M4 전체 13종 사건 주입, 서버 프록시 기반 M2~M4 영역 데이터 미리보기, **여러 날 연속 생성(`1~31일`, `+10일`)** 버튼 완성.
- **로컬 E2E 브라우저 확인(`ego-lite`)**: `http://localhost:3001`(API `http://127.0.0.1:8001`)에서 World `w_demo_01` 생성 → Day 0 생성 → `activity_drop` 등록 → Day 1 생성 → `8일 연속 생성`으로 총 10일치(Day 0~9) 생성 및 차트·표·영역 미리보기 동작 확인.

## 전체 검증 명령과 결과 (M1~M4 최종)
1. **Alembic 전체 왕복 마이그레이션 (PostgreSQL 17 `game_data_lab_test` & `game_data_lab`)**
   - 명령: `alembic downgrade base → alembic upgrade head`, `alembic downgrade 0004_m4_qa → alembic upgrade head`
   - 결과: `0001_m1_core` ~ `0005_lore_passage_integrity` 전 리비전 무오류 통과.
2. **백엔드 pytest (`cd apps/api && ../../.venv/bin/pytest -v`)**
   - 결과: **19 passed in 10.58s** (M1 11개 + M2 4개 + M3 2개 + M4 2개)
   - 핵심 통과 항목:
     - 동일 시드 두 world 결정성, `expected_day_index` 멱등성·409·4스레드 동시 생성, 실패 시 트랜잭션 롤백
     - 지갑·인벤토리 원장 리플레이 100% 일치·음수 잔액 0·일별 지표 일치
     - DESIGN 전체 사건 **13종** 실제 데이터 발현 검증(M1 3종 + M2 2종 + M3 3종 + M4 5종) + 패치 회귀 다중 영역 연쇄 반응(M4→M2→M1)
     - 가챠 분포(`GAC-001`, N>=1,200): 허용 오차 **±0.035** 이내 확률표 일치 + `gacha_rate_mismatch` 탐지
     - 세계관: M2↔M3 동일 ID 공유, 모든 정상 관계 근거 단락 존재, 의도 외 충돌 0건, 정상 대조군 A/B 확인
     - `after_seq` 커서 무누락·무중복, 읽기 키의 관리 API 403 거부, 키 미설정 503 거부, 읽기 응답 내 `seed`·`config`·`incident` 및 `/service-incidents` 내 정답 원인 비노출
     - `/observations`의 `observation_input.schema.json`(Draft 2020-12) 검증 통과(전체·`from_day` 시프트·M2 `annotations` 포함·초과 시 `400`)
     - SQLite 방언 이식성 테스트 통과
3. **백엔드 타입 검사 (`cd apps/api && ../../.venv/bin/mypy src tests`)**
   - 결과: `Success: no issues found in 17 source files`.
4. **프론트엔드 타입 검사·빌드·번들 감사 (`cd apps/web && npm run typecheck && npm run build`)**
   - 결과: `tsc --noEmit` 통과, `next build` 통과, `.next/static/` 내 API 키 미포함(`BUNDLE_SECRET_CHECK_OK`).
5. **영역별 1일 생성 용량 실측 (PostgreSQL 17, 기본 설정)**
   - **M1만**: `users=100` `events=209건`(전체 `376KB`), `users=1000` `events=1,957건`(전체 `1.44MB`)
   - **M1+M2**: `users=100` `events=641건`(전체 `1.16MB`), `users=1000` `events=6,100건`(전체 `4.05MB`)
   - **M1+M2+M3**: `users=100` `events=629건`(`lore` `200KB`, 전체 `1.34MB`), `users=1000` `events=5,975건`(`lore` `200KB`, 전체 `4.20MB`)
   - **M1~M4 전체 활성**:
     - `users=100`: `events=679건`, `dau=56`, `qa` 8개 테이블 `344KB`, `events`(인덱스 포함) `368KB`, 전체 `1.70MB`
     - `users=1000`: `events=5,899건`, `dau=542`, `qa` 8개 테이블 `424KB`, `events`(인덱스 포함) `2.31MB`, 전체 `4.55MB`

## M1·M2 회귀 수정 및 M3 추가 검증 (2026-12-05)

- **에디터**: world 전환 요청이 진행되는 동안 직전 world의 폼과 생성 버튼을 숨기고 이전 조회를 취소한다. 영역 미리보기와 설정 초안 조회를 분리했으며, seed 0과 API 입력 오류를 정상 표시한다.
- **M1·M2 API**: 부분 `domains` 설정을 병합하고, 설정·사건 등록·하루 생성에서 같은 world 잠금을 사용한다. 입력 범위를 벗어난 seed와 잘못된 M1~M3 사건을 등록 전에 거부한다. 잘못 저장된 사건은 409로 식별하고 관리 API나 에디터에서 향후 주입을 취소할 수 있다. 부분 취소는 이미 적용된 기간을 보존한다. 관리·읽기 키가 같으면 해당 값의 관리 요청을 거부한다.
- **M2 생성**: 업그레이드한 world의 빈 공용 카탈로그는 다음 하루 생성에서 초기화한다. 운영·커뮤니티를 켰을 때만 일정·길드를 초기화한다. 퀘스트 완료는 지정 스테이지 클리어와 연결하고, 스테이지 시도 및 운영·커뮤니티 증분 이벤트와 버전 복귀 패치를 기록한다. M2 세션 데이터가 M1 접속을 요구하는 동작을 DESIGN에 명시했다.
- **M3 생성 및 읽기**: 늦게 켠 world에도 첫 활성일에 기준 정사, 다음 활성일에 버전 개정 대조군을 만든다. 잘못된 개체·기간과 성립하지 않는 정사 충돌을 등록 시 검증한다. 지정한 정사 버전은 다른 버전으로 바꿔 주입하지 않는다. 생성된 발행 이벤트에 관계·근거 ID를 포함하고 읽기 문구에서 사건 정답을 직접 암시하는 이름을 제거했다. 관계가 참조하는 근거 단락을 보호하는 FK를 `0005_lore_passage_integrity`에 반영했고, 별도 `0006_incident_cancellation`으로 취소 상태를 저장한다. 기존 로컬 개발 DB는 0006과 취소 컬럼이 적용된 상태로 확인했다.
- **검증**: 격리한 PostgreSQL에서 `pytest -q` **23개 통과**, `mypy src tests` **18개 파일 통과**, `alembic check`와 0004↔0006 왕복 통과. 임시 SQLite에서 같은 마이그레이션 왕복 통과. 웹 `npm run build`, `npm run typecheck`, 시험용 키의 클라이언트 번들 미포함 확인. 브라우저에서 2.5초 지연 world 전환, 미리보기 변경 시 초안 유지, seed 0, 사건 422·취소, Day 0 생성, M3 관계 읽기 확인. 임시 서비스와 DB를 정리했다.
- **범위**: 변경 이후 생성하는 날짜에 새 증분 이벤트와 중립적인 세계관 문구를 적용한다. 기생성 이벤트·문서는 재생성하지 않았다. M4는 전체 테스트로 회귀를 확인했고 별도 결함 검토는 수행하지 않았다.

## M4 추가 검증 및 수정 (2026-12-05)

- **재현**: 문자열 요청 수가 201로 등록된 뒤 하루 생성 500. 합성 헬스 체크 타임아웃이 POST로 기록됨. 서로 다른 경로의 중복 요청 그룹에 동일 키가 붙음. 마지막 타임아웃 전에 복구가 기록됐고, 첫 빌드 장애에도 실재하지 않는 이전 버전으로 롤백이 기록됨.
- **수정**: M4 사건 유형별 입력을 검증한다. 요청 수·중복 그룹 수는 1~100, 경로·테스트 ID는 합성 카탈로그를 사용한다. 요청의 메서드·서비스·사용자 참조를 경로에 맞추고 같은 재시도 그룹끼리만 키를 공유한다. 복구는 마지막 실패 이후에 기록하며, 롤백은 실제 이전 정상 빌드가 있을 때 수행한다. 롤백 뒤 해당 일자와 이후 요청·스팬·로그는 복귀한 빌드를 참조한다. 첫 빌드에 복귀 대상이 없으면 완화로 기록한다.
- **이벤트 및 토글**: M4 첫 활성일에 빌드를 생성하고, 빌드·테스트 실행·관측 장애·복구를 증분 이벤트에 싣는다. API 요청 이벤트에 요청·빌드 ID를 포함한다. M4를 끄면 예약된 M4 사건은 M1·M2 지표에 영향을 주지 않는다. 회귀와 flaky 사건이 같은 테스트에 적용돼도 두 현상이 모두 남는다.
- **검증**: 격리한 PostgreSQL에서 `pytest -q` 26개 통과(회귀 테스트 3개 추가), `mypy src tests`와 `alembic check` 통과. `npm run build`, `npm run typecheck`, 시험용 키 번들 미포함 확인. ego-browser에서 오류 입력 거부, 합성 타임아웃 등록·생성, 관측 장애·복구 미리보기를 확인했다. 공개 합성 헬스 경로 GET 타임아웃 25건은 각각 스팬 2개와 로그 1개로 연결됐고 복구 시각은 마지막 실패보다 늦었다. 임시 서버와 DB 정리 완료.
- 생성기 버전은 `m4-1.2`. 스키마 변경과 기생성 레코드 재생성은 없었다. QA 롤백은 합성 QA 관측에 적용되며 편집기의 설정 버전을 재작성하지 않는다.

## 못 한 것 / 범위 밖
- 배포, 클라우드 PostgreSQL 실연결, 예약 실행(cron), 공개 배포용 관리자 로그인 방식, 외부 API 연동, `gameops-ai` 수정 (모두 `TASK-01` 범위 밖).

## 다음 작업
- 후속 과제(별도 승인 필요): 배포 서비스·관리자 로그인 방식 결정, 클라우드 PostgreSQL 연결 및 하루 1회 cron, 소비 프로젝트(`gameops-ai` 등) 연동.

## 미결정
- 배포 서비스와 관리자 로그인 방식
- GameOps AI의 연결 작업(그쪽 저장소에서 별도 진행)
- 다른 소비 프로젝트의 요구 데이터
