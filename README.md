# 주문 메일 처리 + 거래 메일 조회 챗봇

팀 프로젝트 저장소. 기획 문서는 `docs/`(PRD, IA, spec, plan)에 있다.

- **배포 주소:** https://veriorder.vercel.app (Vercel). 배포한 뒤에는 `py scripts/smoke_check.py`로 로그인 없이 내용이 새지 않는지 확인한다.
- **로그인:** Google 로그인. 처음 들어오면 회원가입이고 역할은 일반이다.
- **시연 자료:** 업무 자료는 모두 가상이다. 실제 거래처·실명·실제 메일은 쓰지 않는다.

## 구조
- `app/` — Next.js 화면 (TypeScript)
- `app/styles/` — 화면 모양(CSS). **디자인 값(색·글자 크기·모서리·띠·상태 색)은 `app/styles/tokens.css`의 `:root` 한곳에서만 정한다.** 나머지 파일은 `base`(틀·버튼·칩), `lists`(목록·카드), `app`(사이드바·설정 구조·폰), `motion`(움직임)이고 각각 300줄 이하다. 기능별 CSS는 `web/features/<기능>/<기능>.css`에 있다
- `web/` — 화면 부품과 업무 규칙(TypeScript). 안쪽으로만 의존한다: `domain/`(순수 규칙과 시험) ← `features/`(화면별 부품) ← `data/`·`infra/`(읽기·서버·쿠키)
- `api/` — Vercel 서버 함수 (Python). 길잡이 `api/index.py` 하나가 `/api/<이름>`을 `src/vibecoding_project/routes/<이름>.py`로 넘긴다(Hobby 플랜의 함수 12개 제한, `docs/features/api-router.md`). 크론이 직접 부르는 `api/collect_market.py`만 따로 둔다
- `src/vibecoding_project/` — Python 업무 규칙. `domain/`은 DB·프레임워크를 모르고, `adapters/`가 외부와 닿는다
- `tests/` — Python 시험 (표준 `unittest`)

## 실행
```bash
npm install
npm run dev          # http://localhost:3000
```

## 시험
```bash
uv sync
uv run python -m unittest discover tests
```

화면 쪽(`web/`)은 아래 세 가지를 모두 돌려 통과를 확인한다(`npm test`는 `web/**/*.test.ts`를 `node --test`로 돌린다).
```bash
npx tsc --noEmit    # 타입 검사
npm run lint       # 린트
npm test           # 화면 쪽 시험
```

`npm run dev`는 `api/*.py`를 서빙하지 않는다. Python 함수는 시험으로 확인하고, 배포 환경에서의 동작은 Vercel에 올린 뒤 확인한다(아직 미확인).

## 로컬에서 서버 함수까지 확인
`npm run dev`는 Python을 돌리지 않는다. 챗봇·승인 같은 서버 함수까지 보려면 `scripts/dev_api.py`로 서버 함수를 8000번에 띄우고 화면을 `CHAT_API_ORIGIN=http://localhost:8000 npm run dev`로 띄운다(`docs/debug-note.md` 4장).

## 화면 직접 보기 (시험 자료 모드)
DB·구글 로그인 없이 가상 자료로 화면을 확인할 때 쓴다. 이 모드에서는 화면에 "시험 자료" 표시가 보인다.
```bash
TEST_DATA_MODE=1 npm run dev -- --port 3200   # http://localhost:3200
```
로그인 화면의 "임시용 로그인" 버튼(개발·시연용, 일반 역할)으로 들어간다. 이 버튼은 개발 환경에서만 보이고, 운영(production)에서는 `ALLOW_DEV_LOGIN=1`이 있어야 보인다(`web/data/devSession.ts`). 실제 DB 모드와 구글 로그인은 직접 확인해야 한다. 화면은 폭 1366·768·375px에서 열어 본다.

## 문서 목록 (`docs/`)
| 구분 | 문서 |
|---|---|
| 기획 | `research.md`, `interview.md`(+`interviews/`, `personas/`), `prd.md`, `GLOSSARY.md`, `IA.md`, `uj.md`, `ERD.md`, `spec.md`, `data-source.md` |
| 만들기 | `plan.md`(조각 표), `features/`(기능별 문서), `decisions.md`, `collab.md` |
| 하네스·스킬 | `CLAUDE.md`(저장소 맨 위), `harness.md`, `skills.md`, `references.md`(+`references/`) |
| 확인 | `test-data.md`, `qa.md`, `qa/`(두 계정 확인 절차서), `coverage.md`, `review.md`, `debug-note.md`, `retro.md` |
| 평가표 | `01-prd.md`, `02-plan.md`, `03-data-or-automation.md`, `04-test-report.md` |

## 첫 관리자 만들기
앱은 Google로 처음 로그인하면 회원 줄이 생기고 역할은 `general`(일반)로 시작한다. 역할은 관리자만 바꿀 수 있어서 **첫 관리자는 DB에서 한 번 직접** 만든다(`docs/spec.md` Q-10, FR-025a). 첫 관리자는 지현이다.
1. 첫 관리자가 될 사람이 배포 주소에서 **Google로 로그인**한다(회원 줄이 만들어짐).
2. Supabase → SQL 편집기에서 회원 id를 찾는다: `select id, email, role from profiles;`
3. 그 회원의 역할을 바꾼다: `update profiles set role = 'admin' where id = '<위에서 찾은 id>';`
4. 다시 로그인해 `/admin`이 열리는지 확인한다. 다른 계정으로 `/admin`을 직접 입력하면 내용이 보이지 않아야 한다.
5. 그 뒤 다른 사람의 역할(일반, 경영)은 관리자가 `/admin`의 회원 목록에서 바꾼다. 이메일 주소와 id는 문서·채팅에 적지 않는다.

## 환경변수
`.env.example`을 복사해 `.env`를 만들고 값을 직접 넣는다. 키는 커밋하지 않는다.
