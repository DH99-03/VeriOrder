# 주문 메일 처리 + 거래 메일 조회 챗봇

팀 프로젝트 저장소. 기획 문서는 `docs/`(PRD, IA, spec, plan)에 있다.

- **배포 주소:** https://veriorder.vercel.app (Vercel). 배포한 뒤에는 `py scripts/smoke_check.py`로 로그인 없이 내용이 새지 않는지 확인한다.
- **로그인:** Google 로그인. 처음 들어오면 회원가입이고 역할은 일반이다.
- **시연 자료:** 업무 자료는 모두 가상이다. 실제 거래처·실명·실제 메일은 쓰지 않는다.

## 구조
- `app/` — Next.js 화면 (TypeScript)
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

`npm run dev`는 `api/*.py`를 서빙하지 않는다. Python 함수는 시험으로 확인하고, 배포 환경에서의 동작은 Vercel에 올린 뒤 확인한다(아직 미확인).

## 로컬에서 서버 함수까지 확인
`npm run dev`는 Python을 돌리지 않는다. 챗봇·승인 같은 서버 함수까지 보려면 `scripts/dev_api.py`로 서버 함수를 8000번에 띄우고 화면을 `CHAT_API_ORIGIN=http://localhost:8000 npm run dev`로 띄운다(`docs/debug-note.md` 4장).

## 문서 목록 (`docs/`)
| 구분 | 문서 |
|---|---|
| 기획 | `research.md`, `interview.md`(+`interviews/`, `personas/`), `prd.md`, `GLOSSARY.md`, `IA.md`, `uj.md`, `ERD.md`, `spec.md`, `data-source.md` |
| 만들기 | `plan.md`(조각 표), `features/`(기능별 문서), `decisions.md`, `collab.md` |
| 하네스·스킬 | `CLAUDE.md`(저장소 맨 위), `harness.md`, `skills.md`, `references.md`(+`references/`) |
| 확인 | `test-data.md`, `qa.md`, `qa/`(두 계정 확인 절차서), `coverage.md`, `review.md`, `debug-note.md`, `retro.md` |
| 평가표 | `01-prd.md`, `02-plan.md`, `03-data-or-automation.md`, `04-test-report.md` |

## 환경변수
`.env.example`을 복사해 `.env`를 만들고 값을 직접 넣는다. 키는 커밋하지 않는다.
