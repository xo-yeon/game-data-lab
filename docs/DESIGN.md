# 설계

## 목적
여러 프로젝트가 재사용할 합성 게임 데이터 공급처. 실제 게임 서비스에서 쓰는 정보 구조를 넓게 설계하고 단계별로 구현한다.

## 장르
자체 설정의 수집형 RPG 1종. 다른 장르는 나중에 `game` 단위로 추가할 수 있게 한다.

## 영역과 단계
| 단계 | 영역 | 데이터 |
|---|---|---|
| 1 | 유저 | 가명 ID, 가입일, 국가, 기기 플랫폼, 세그먼트 |
| 1 | 접속 | 세션 시작·종료, 접속 시간, 게임 버전 |
| 1 | 경제 | 재화 원장, 보상, 상점 구매 |
| 2 | 진행 | 레벨, 퀘스트, 스테이지, 튜토리얼 |
| 2 | 아이템 | 캐릭터, 장비, 인벤토리, 가챠(확률 표 포함) |
| 3 | 매출 | 가상 상품, 결제, 환불 |
| 3 | 운영 | 공지, 이벤트 일정, 패치, 점검, 서버 오류 |
| 4 | 커뮤니티 | 길드, 신고, 문의, 리뷰 |

전체를 고려해 확장 가능하게 만들되 **구현은 현재 단계만** 한다.

## 기술 스택
- `apps/web`: Next.js(App Router) + TypeScript + Tailwind CSS
- `apps/api`: FastAPI + Pydantic v2 + SQLAlchemy 2.0 + Alembic
- DB: 로컬 개발은 SQLite, 배포는 PostgreSQL. 두 방언에서 동작해야 하며 Docker는 요구하지 않는다.
- 배포 목표(후속, 승인 필요): Vercel + 관리형 PostgreSQL(예: Neon) + 하루 1회 cron. 무료 한도·이용 조건·Python 실행 제한은 배포 전에 공식 문서로 확인한다.

## 핵심 개념
- **world**: 설정과 시드를 가진 가상 게임 하나. 가상 시작 시각(UTC)을 가진다.
- **day**: world의 가상 하루. `(world_id, day_index)`는 유일하다.
- **event**: 추가만 하는 기록. 전역 증가 `seq`를 가진다.
- **incident**: 특정 기간에 주입하는 사건. 관리 영역에만 저장한다.

## 1단계 표
| 표 | 주요 열 |
|---|---|
| worlds | world_id, name, seed, config(JSON), epoch_start_utc, next_day_index |
| players | world_id, user_id, segment, country, platform, joined_day |
| wallets | world_id, user_id, currency, balance |
| days | world_id, day_index, status, event_count, generated_at |
| events | seq, event_id, world_id, day_index, virtual_tick, user_id, event_type, game_version, payload(JSON) |
| daily_metrics | world_id, day_index, dau, sessions, currency_supply, currency_sink |
| incidents | world_id, type, start_day, end_day, params(JSON) — 읽기 API 비공개 |

## 이벤트 (1단계)
공통: `event_id, event_type, virtual_tick(world 시작 후 초), user_id, game_version, payload`

| event_type | payload |
|---|---|
| session_started | session_id |
| session_ended | session_id, duration_seconds |
| currency_changed | transaction_id, currency, delta, balance_after, source |

`session_started`와 `currency_changed`는 GameOps AI의 입력 계약(`portfolio-observations-1`)과 필드가 같아야 한다.

## 에디터 설정 (1단계)
| 설정 | 기본값 | 범위 |
|---|---|---|
| seed | 임의 | 정수 |
| 유저 수 | 100 | 10~1000 |
| 일일 접속률 | 0.6 | 0~1 |
| 퀘스트 보상 골드 | 100 | 0 이상 |
| 상점 가격 골드 | 80 | 1 이상 |
| 구매 확률 | 0.4 | 0~1 |

사건 (1단계): `activity_drop`(접속률 감소), `reward_duplicate`(다른 거래 ID로 같은 보상 반복), `farming`(특정 계정 반복 수급).

설정 변경은 다음에 생성하는 날부터 적용한다. 이미 만든 날은 바꾸지 않는다.

## 생성 규칙
- 같은 시드·설정 이력·생성기 버전이면 같은 결과.
- 하루 생성은 한 트랜잭션. 실패하면 아무것도 남지 않는다.
- 이미 만든 날을 다시 요청해도 중복이 없다.
- 같은 world의 동시 생성은 막는다.
- 잔액은 음수가 될 수 없고 `이전 잔액 + delta = balance_after`.

## 용량 (추정, 실측 필요)
유저 1,000명 × 하루 30건 × 500B ≈ 하루 15MB(인덱스 제외). 기본 100명. 후속 단계에서 원본 이벤트는 30~90일 보관하고 daily_metrics는 계속 보관한다.

## 참고
`xo-yeon/ai-portfolio-hub`의 이벤트 형식·원장·멱등성·가상 시간·정답 분리 설계를 참고할 수 있다. 코드를 복사하거나 그 저장소를 수정하지 않는다.
