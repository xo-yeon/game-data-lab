# 설계

## 목적
여러 프로젝트가 재사용할 합성 게임 데이터 공급처. 실제 게임 서비스에서 쓰는 정보 구조를 넓게 설계하고 단계별로 구현한다.

## 장르
자체 설정의 수집형 RPG 1종. 다른 장르는 나중에 `game` 단위로 추가할 수 있게 한다.

## 소비 프로젝트와 필요한 데이터
| 프로젝트 | 필요한 데이터 |
|---|---|
| GameOps AI | 접속, 재화, 결제, 진행, 이벤트 일정, 패치, 일별 지표 |
| LoreGraph | 세계관 문서, 개체, 관계, 정사 버전, 유효 기간, 충돌 사례 |
| QA Sentinel | 빌드, 테스트 사례·실행 결과, API 요청, 오류·추적·로그, 장애·복구 이력 |

BioGuard(의료)와 Agent Platform의 실행 기록은 게임 데이터가 아니므로 만들지 않는다.

## 데이터 영역 (모두 구현 대상)
| 마일스톤 | 영역 | 데이터 |
|---|---|---|
| M1 | 유저 | 가명 ID, 가입일, 국가, 플랫폼, 세그먼트 |
| M1 | 접속 | 세션 시작·종료, 접속 시간, 게임 버전 |
| M1 | 경제 | 재화(gold, gem) 원장, 보상, 상점 구매 |
| M2 | 진행 | 레벨, 퀘스트, 스테이지, 튜토리얼 |
| M2 | 아이템 | 캐릭터, 장비, 인벤토리, 가챠(확률 표 포함) |
| M2 | 매출 | 가상 상품, 결제, 환불 (결제수단 정보 없음) |
| M2 | 운영 | 공지, 이벤트 일정, 패치, 점검 |
| M2 | 커뮤니티 | 길드, 신고, 문의, 리뷰 (템플릿으로 만든 가상 문장) |
| M3 | 세계관 | 문서·단락, 개체(인물·장소·세력·아이템), 관계, 정사 버전, 유효 기간 |
| M4 | 품질·장애 | 빌드, 테스트 사례, 테스트 실행, API 요청, 오류 로그, trace/span, 장애, 대응·rollback 기록 |

마일스톤은 순서이며, 하나를 검증한 뒤 다음으로 넘어간다. 외부 실데이터(Steam, Wikidata, GitHub 등)는 포함하지 않는다.

## 일관성 규칙
- 모든 영역은 같은 world, 가상 시간, 게임 버전, ID를 공유한다.
- 아이템·캐릭터 ID는 경제·가챠·세계관에서 같다.
- 패치 → 오류 증가 → 문의 증가 → 접속 감소처럼 사건이 여러 영역에 나타날 수 있어야 한다.
- 결제·가챠 결과는 원장과 인벤토리에 반영된다.

## 기술 스택
- `apps/web`: Next.js(App Router) + TypeScript + Tailwind CSS
- `apps/api`: FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic
- DB: 로컬 개발과 배포 모두 PostgreSQL을 사용한다(Docker 불필요, 로컬은 Homebrew PostgreSQL 17 등 직접 실행). SQLAlchemy 2.0 + Alembic으로 표준 SQL만 사용해 SQLite 테스트 호환성도 유지한다.
- 배포 목표(후속, 승인 필요): Vercel + 관리형 PostgreSQL(예: Neon) + 하루 1회 cron. 무료 한도·이용 조건·Python 실행 제한은 배포 전에 공식 문서로 확인한다.

## 로컬 전용 범위
- 웹의 관리 요청은 Next.js 서버에서 키를 붙인다. 브라우저에 키를 노출하지 않는다.
- 웹에는 로그인이 없다. 공개 배포 전에 관리자 로그인 방식을 정한다.
- 외부 API(Steam 등), AI 모델 호출, 소비 프로젝트 수정은 범위 밖이다.

## 핵심 개념
- **world**: 설정과 시드를 가진 가상 게임 하나. 가상 시작 시각(UTC)을 가진다.
- **day**: world의 가상 하루. `(world_id, day_index)`는 유일하다.
- **event**: 추가만 하는 기록. 전역 증가 `seq`를 가진다.
- **incident**: 특정 기간에 주입하는 사건. 관리 영역에만 저장한다.

## M1 표
| 표 | 주요 열 |
|---|---|
| worlds | world_id, name, seed, config(JSON), epoch_start_utc, next_day_index |
| players | world_id, user_id, segment, country, platform, joined_day |
| wallets | world_id, user_id, currency, balance |
| days | world_id, day_index, status, event_count, generated_at |
| events | seq, event_id, world_id, day_index, virtual_tick, user_id, event_type, game_version, payload(JSON) |
| daily_metrics | world_id, day_index, dau, sessions, currency_supply, currency_sink |
| incidents | world_id, type, start_day, end_day, params(JSON), cancelled — 읽기 API 비공개 |

## M2~M4 표
- M2:
  - `players` 확장 열: `level`, `xp`, `tutorial_completed`, `guild_id`(nullable FK → `guilds`)
  - `items`: `world_id, item_id, name, category, rarity, base_price_gold`
  - `characters`: `world_id, character_id, name, rarity, role, element`
  - `inventories`: `world_id, user_id, asset_type(item|character), asset_id, quantity, updated_day`
  - `gacha_tables`: `world_id, gacha_id, name, cost_currency, cost_amount, rate_table(JSON, 확률 합=1.0), active_from_day, active_to_day`
  - `quests`: `world_id, quest_id, title, quest_type(tutorial|daily|main), reward_gold, reward_gem, reward_xp, reward_item_id, stage_id`
  - `stage_attempts`: `world_id, attempt_id, day_index, virtual_tick, user_id, stage_id, chapter, cleared, duration_seconds, game_version`
  - `products`: `world_id, product_id, name, price_usd_cents, gem_amount, bonus_item_id, is_active` (결제수단 정보 없음)
  - `purchases`: `world_id, purchase_id, day_index, virtual_tick, user_id, product_id, price_usd_cents, gem_granted, status(completed|refunded), refunded_day, game_version`
  - `patches`: `world_id, patch_id, game_version, release_day, virtual_tick, title, notes`
  - `liveops_events`: `world_id, liveops_id, event_kind(event|maintenance), title, start_day, end_day, start_tick, reward_multiplier`
  - `notices`: `world_id, notice_id, day_index, category, title, body, related_patch_id`
  - `guilds`: `world_id, guild_id, name, leader_user_id, created_day, member_count`
  - `reports`: `world_id, report_id, day_index, virtual_tick, reporter_user_id, target_user_id, reason_code, summary`
  - `tickets`: `world_id, ticket_id, day_index, virtual_tick, user_id, category, status, subject, body, game_version`
  - `reviews`: `world_id, review_id, day_index, virtual_tick, user_id, platform, rating(1~5), title, body, game_version`
- M3:
  - `canon_versions`: `world_id, canon_version_id, label, game_version, introduced_day, is_active`
  - `lore_documents`: `world_id, document_id, canon_version_id, title, doc_type(chronicle|codex|biography|artifact_log), published_day, game_version`
  - `lore_passages`: `world_id, passage_id, document_id, passage_index, text`
  - `entities`: `world_id, entity_id, entity_type(character|item|location|faction|npc), name, summary` (`CHR-*`/`ITM-*`는 M2와 동일 ID 공유)
  - `relations`: `world_id, relation_id, canon_version_id, subject, predicate, object, valid_from, valid_to, passage_id(nullable), published_day`
- M4:
  - `builds`: `world_id, build_id, game_version, patch_id(nullable FK → patches), commit_sha, built_day, virtual_tick, status(released|rolled_back)`
  - `test_cases`: `world_id, test_case_id, suite, title, target, is_critical`
  - `test_runs`: `world_id, test_run_id, day_index, virtual_tick, build_id, test_case_id, status(passed|failed|flaky), duration_ms, error_signature(nullable)`
  - `api_requests`: `world_id, request_id, day_index, virtual_tick, trace_id, build_id, user_id(nullable), method, route, status_code, latency_ms, request_key`
  - `spans`: `world_id, span_id, day_index, trace_id, parent_span_id(nullable), build_id, service, operation, start_tick, duration_ms, status(ok|error|timeout)`
  - `logs`: `world_id, log_id, day_index, virtual_tick, trace_id, span_id, build_id, level(INFO|WARN|ERROR), service, message, error_code(nullable)`
  - `service_incidents`: `world_id, service_incident_id, opened_day, resolved_day(nullable), virtual_tick, build_id, severity(sev1|sev2|sev3), status(open|mitigated|resolved), affected_route, symptom_summary` (관측 기록만, 주입 정답 `incidents`와 완전 분리)
  - `recovery_actions`: `world_id, action_id, day_index, virtual_tick, service_incident_id, build_id, action_type(mitigate|rollback|hotfix|restart), target_version(nullable), notes`

## 이벤트
공통: `event_id, event_type, virtual_tick(world 시작 후 초), user_id, game_version, payload`

| event_type | payload |
|---|---|
| session_started | session_id |
| session_ended | session_id, duration_seconds |
| currency_changed | transaction_id, currency, delta, balance_after, source |

M2: `quest_completed, stage_attempted, stage_cleared, level_up, item_changed, gacha_pulled, purchase_completed, purchase_refunded, patch_released, notice_published, liveops_started, guild_created, report_created, ticket_created, review_posted`
M3: `content_published {document_id, relation_id, passage_id, canon_version, subject, predicate, object, valid_from, valid_to}`
M4: `api_request {route, status_code, latency_ms, trace_id, request_id, build_id}` (인증 없이 호출하는 합성 요청은 user_id가 null), `build_released`, `test_run_completed`, `service_incident_opened`, `recovery_action_recorded`

`session_started`와 `currency_changed`는 GameOps AI의 입력 계약(`portfolio-observations-1`)과 필드가 같아야 한다.

## 에디터 설정
| 설정 | 기본값 | 범위 |
|---|---|---|
| seed | 임의 | 정수 |
| 유저 수 | 100 | 10~1000 |
| 일일 접속률 | 0.6 | 0~1 |
| 퀘스트 보상 골드 | 100 | 0 이상 |
| 상점 가격 골드 | 80 | 1 이상 |
| 구매 확률 | 0.4 | 0~1 |
| 게임 버전 | 1.0.0 | 1~40자 |
| 가챠 실행 확률 | 0.35 | 0~1 |
| 인앱 결제 확률 | 0.12 | 0~1 |
| 기본 환불률 | 0.02 | 0~1 |

영역별로 켜고 끌 수 있다(`domains`).

사건
- 운영(M1·M2): `activity_drop`, `reward_duplicate`, `farming`, `refund_spike`, `gacha_rate_mismatch`
- 세계관(M3): `canon_conflict`(같은 버전·기간의 상충 주장), `timeline_error`, `missing_source`. 정상 대조군(버전이 달라 충돌이 아닌 경우)도 만든다.
- 품질(M4): `api_5xx`, `timeout`, `duplicate_request`, `regression_after_patch`, `flaky_test`

설정 변경은 다음에 생성하는 날부터 적용한다. 이미 만든 날은 바꾸지 않는다.
M2 진행·가챠·매출과 유저 커뮤니티 이벤트는 M1 접속 세션을 사용하므로 `m1_core`가 필요하다. 공용 아이템·캐릭터 카탈로그는 M3에서도 사용한다. 기존 world에 공용 카탈로그가 비어 있으면 다음 하루 생성 트랜잭션에서 채운다. 운영 일정과 길드는 해당 영역의 첫 생성 시 초기화한다.
M3 기준 정사와 시대 이동 대조군은 세계관을 켜고 생성한 첫날에 발행한다. 버전 개정 대조군은 그다음 세계관 생성일에 발행한다.
M4 빌드는 품질 영역을 켜고 실제로 생성한 날부터 기록한다. QA 롤백 후에는 복구 시점부터 QA 요청·스팬·로그가 이전 정상 빌드를 사용하고, 설정 버전을 변경하면 새 QA 빌드를 기록한다. 이전 정상 빌드가 없으면 완화 조치를 기록한다. QA 롤백은 world의 편집기 설정을 재작성하지 않는다. M4가 꺼진 날에는 M4 사건이 접속이나 커뮤니티 지표에 영향을 주지 않는다.

## 생성 규칙
- 같은 시드·설정 이력·생성기 버전이면 같은 결과.
- 하루 생성은 한 트랜잭션. 실패하면 아무것도 남지 않는다.
- 이미 만든 날을 다시 요청해도 중복이 없다.
- 같은 world의 동시 생성은 막는다.
- 잔액은 음수가 될 수 없고 `이전 잔액 + delta = balance_after`.

## 용량
유저 1,000명 × 하루 30건 × 500B ≈ 하루 15MB(인덱스 제외). M1만의 추정이며 M2~M4를 켜면 늘어난다. 기본 100명. 후속 단계에서 원본 이벤트는 30~90일 보관하고 daily_metrics는 계속 보관한다.

### 실측 (2026-12-05, PostgreSQL 17, 기본 설정, 1일 생성)
이후 수정 전의 측정값이다.
- **M1만**: `users=100` `events=209건`(전체 `376KB`), `users=1000` `events=1,957건`(전체 `1.44MB`)
- **M1+M2**: `users=100` `events=641건`(전체 `1.16MB`), `users=1000` `events=6,100건`(전체 `4.05MB`)
- **M1+M2+M3**: `users=100` `events=629건`(`lore` `200KB`, 전체 `1.34MB`), `users=1000` `events=5,975건`(`lore` `200KB`, 전체 `4.20MB`)
- **M1~M4 전체 활성**:
  - `users=100`: `events=679건`, `dau=56`, `qa` 8개 테이블 `344KB`, `events`(인덱스 포함) `368KB`, 전체 `1.70MB`
  - `users=1000`: `events=5,899건`, `dau=542`, `qa` 8개 테이블 `424KB`, `events`(인덱스 포함) `2.31MB`, 전체 `4.55MB`

## 참고
`xo-yeon/ai-portfolio-hub`의 이벤트 형식·원장·멱등성·가상 시간·정답 분리 설계를 참고할 수 있다. 코드를 복사하거나 그 저장소를 수정하지 않는다.
