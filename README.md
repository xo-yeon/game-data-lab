# Game Data Lab

GameOps AI·LoreGraph·QA Sentinel이 쓸 가상의 수집형 RPG 데이터를 만들고, DB에 쌓고, 다른 프로젝트에 읽기 API로 제공하는 사이트.

```
에디터 설정 → [생성] 버튼 → DB 저장 → 읽기 API → 소비 프로젝트(GameOps AI 등)
```

모든 데이터는 합성이다. 현재 상태: **M1~M4 로컬 구현 완료.** 배포, 하루 1회 예약 실행, 소비 프로젝트 연동은 아직 없다.

```mermaid
flowchart LR
    B[브라우저] --> W["Next.js :3000<br/>에디터 + API 프록시"]
    W -->|Bearer 키| A["FastAPI :8000<br/>생성 엔진 + 읽기 API"]
    A --> D[("PostgreSQL 17<br/>game_data_lab")]
    C[소비 프로젝트] -.->|"읽기 키 (미연동)"| A
```

## 문서
- [AGENTS.md](AGENTS.md): 작업 규칙
- [docs/DESIGN.md](docs/DESIGN.md): 범위, 구조, 데이터 모델
- [docs/API.md](docs/API.md): API 계약
- [HANDOFF.md](HANDOFF.md): 현재 상태와 다음 작업

## 로컬 실행 방법 (PostgreSQL 17 + FastAPI + Next.js)

### 1. 로컬 PostgreSQL 준비 (macOS Homebrew)
```bash
brew install postgresql@17
brew services start postgresql@17
/opt/homebrew/opt/postgresql@17/bin/createdb game_data_lab
/opt/homebrew/opt/postgresql@17/bin/createdb game_data_lab_test
```

### 2. 환경 변수 설정
`.env.example`을 복사해 루트에 `.env` 파일을 만들고 로컬 DB 주소와 임의 키를 입력합니다(`.env`는 git에 커밋하지 않습니다).
```bash
cp .env.example .env
```
필수 변수: `DATABASE_URL`, `TEST_DATABASE_URL`, `GDL_ADMIN_KEY`, `GDL_READ_KEY`, `GDL_CORS_ORIGINS`, `GDL_API_BASE_URL`.
검증은 `TEST_DATABASE_URL`에 지정한 DB의 데이터를 초기화하므로 개발 DB와 이름이 다른 전용 테스트 DB를 사용합니다. 관리 키와 읽기 키에는 서로 다른 값을 설정합니다.

### 3. 백엔드 API (`apps/api`)
```bash
python3 -m venv .venv
.venv/bin/pip install -e "apps/api[dev]"
cd apps/api
../../.venv/bin/alembic upgrade head
../../.venv/bin/uvicorn gdl.main:app --reload --port 8000
```

### 4. 프론트엔드 에디터 (`apps/web`)
```bash
cd apps/web
npm install
npm run dev
```
브라우저에서 `http://localhost:3000`에 접속합니다. 관리/읽기 키는 Next.js 서버 Route Handler에서만 부착되며 브라우저 번들에는 포함되지 않습니다.

### 5. 저장 데이터 확인
웹에서 world를 만든 뒤 하루 생성을 실행해야 이벤트와 지표가 쌓인다.
```bash
psql -d game_data_lab -c "SELECT world_id, name, next_day_index FROM worlds"
```

### 6. 검증 명령
```bash
# 백엔드 테스트 및 타입 검사
cd apps/api && ../../.venv/bin/pytest -v && ../../.venv/bin/mypy src tests

# 프론트엔드 타입 검사 및 빌드
cd apps/web && npm run typecheck && npm run build
```
