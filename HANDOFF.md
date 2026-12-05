# 인수인계

## 현재 상태 (2026-12-05)
- M1~M4 로컬 구현 완료(PostgreSQL 17 + FastAPI + Next.js). 로컬 DB를 SQLite 대신 PostgreSQL로 바꾼 것은 사용자 승인 사항이다.
- 마이그레이션 head: `0006_incident_cancellation`(개발 DB 적용 확인). 생성기 버전: `m4-1.2`.
- 개발 DB `game_data_lab`: world 1개(`world1`, 100명), 생성한 날 0일.
- M1~M4 코드는 커밋 `027fd1a`로 `origin/main`에 있다.
- 첫 작업 지시서 `docs/TASK-01.md`는 완료되어 삭제했다.

## 구현 내용
- 읽기·관리 API(`docs/API.md`), 사건 13종(M1 3 + M2 2 + M3 3 + M4 5), 영역 간 연쇄(M4 → M2 → M1).
- 웹 에디터: world 생성·설정, 영역 토글, 하루/연속(1~31일) 생성, 사건 등록·취소, 지표 차트·표, 영역 미리보기.

## 마지막 검증 기록 (2026-12-05, 문서 정리 때 재실행하지 않음)
- 격리한 PostgreSQL에서 `pytest -q` 26개 통과, `mypy src tests`, `alembic check` 통과.
- `npm run typecheck`, `npm run build` 통과. 클라이언트 번들에 시험용 키 미포함 확인.
- 브라우저에서 world 전환, 사건 등록·취소, 하루 생성, M3·M4 미리보기 확인.
- `/observations`가 `observation_input.schema.json`(시험용 사본) 검증 통과.

## 알아둘 점
- 수정 이전에 생성한 이벤트·문서는 재생성하지 않았다.
- QA 롤백은 합성 QA 관측에만 적용되며 world의 설정 버전을 바꾸지 않는다.

## 다음 작업
1. 로컬에서 여러 날 생성·사건 주입을 해 보고 데이터 확인.
2. 후속(각각 승인 필요): 배포 서비스·관리자 로그인 방식 결정 → 클라우드 PostgreSQL 연결·배포 → 하루 1회 cron → 소비 프로젝트 연동.

## 미결정
- 배포 서비스와 관리자 로그인 방식
- GameOps AI 연결 작업(그쪽 저장소에서 별도 진행)
- LoreGraph·QA Sentinel이 추가로 필요로 하는 데이터
