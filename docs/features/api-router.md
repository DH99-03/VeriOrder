# 기능: 서버 함수를 길잡이 하나로 합치기 (Vercel Hobby의 함수 12개 제한)

## 1. 한 줄 요약
`/api/<이름>` 요청을 **서버 함수 하나(`api/index.py`, 길잡이)**가 받아 `src/vibecoding_project/routes/<이름>.py`의 `serve`로 넘긴다. 주소와 동작은 그대로이고 함수 수만 줄었다.

## 2. 왜
- 2026-10-28에 화면 8조각이 main에 합쳐지자 운영 배포가 실패했다: `exceeded_serverless_functions_per_deployment`, "No more than 12 Serverless Functions can be added to a Deployment on the Hobby plan."
- 그때 함수는 Python 11개(`api/*.py`)에 화면 쪽 서버 경로 3개(`/inbox/[id]`, `/orders/[id]`, `/orders/export`)가 더해져 14개 안팎이었다(Vercel이 세는 방식은 직접 확인하지 못해 추정).
- 화면의 [id] 두 경로를 정적으로 바꾸고 함수 한두 개를 합치는 안은 **12개에 겨우 맞아 여유가 0**이다. 기능을 하나 더하면 또 막힌다. 그래서 구조로 해결했다.

## 3. 구조
| 파일 | 하는 일 |
|---|---|
| `api/index.py` | Vercel 서버 함수. `class handler(BaseHTTPRequestHandler)`를 글자 그대로 쓰고 `routes.router.route`에 넘긴다 |
| `api/collect_market.py` | 크론이 직접 부르는 별도 함수(그대로 둠) |
| `src/vibecoding_project/routes/router.py` | 이름표(`ROUTES`)에 있는 이름만 불러와 `serve(handler)`로 넘긴다. 없으면 404 JSON, GET 전용인데 다른 방식이면 405 JSON |
| `src/vibecoding_project/routes/<이름>.py` | 예전 `api/<이름>.py`의 처리. `class handler` 대신 `serve(handler)` 함수가 되었다. 판단은 여전히 `entrypoints/`에 있다 |
| `vercel.json` | `rewrites`: `/api/:fn` → `/api/index`. 이름이 `fn` 쿼리로 전달된다(Vercel 문서: 이름 붙은 파라미터는 쿼리 문자열로 전달) |

- 이름은 `fn` 쿼리가 있으면 그것, 없으면 경로의 마지막 조각을 쓴다(로컬 시험과 Vercel이 원래 경로를 넘기는 경우 모두 동작).
- 필요한 이름만 그때 불러온다(지연 불러오기). `health`를 불러도 챗봇(anthropic, langgraph)이나 엑셀(openpyxl) 모듈은 안 올라온다(시험이 확인).
- 이름표에 없는 이름은 불러오지 않고 입력을 되돌려 보여 주지도 않는다(경로 조작 방지).
- 함수 수: Python 2개(길잡이 + `collect_market`) + 화면 3개 = 5개 안팎. Vercel이 세는 방식이 달라도 12개와 여유가 크다.

## 4. 앞으로 기능을 더할 때
1. `src/vibecoding_project/routes/<이름>.py`에 `serve(handler)`를 만든다(JSON이면 `serve_request(handler, _handle, os.environ.get)`).
2. `routes/router.py`의 `ROUTES`에 이름을 더한다.
3. **`api/`에 새 파일을 만들지 않는다.** `tests/test_api_functions.py`가 `api/` 안의 함수 파일 수 상한(4개)과 이름표·파일 일치를 확인한다.

## 5. 시험 (2026-10-28)
- `tests/test_api_functions.py` 22개(구조 시험 + 실제로 서버를 띄운 호출), `tests/test_health.py`는 길잡이를 거쳐 호출한다. 두 가지 주소 모양(`/api/<이름>`, `/api/index?fn=<이름>`)으로 모든 이름을 호출해 404나 501이 아닌지 본다.
- 변이 시험 8개(이름표 검사 제거, GET 전용 검사 제거, `fn` 쿼리 무시, 챗봇 모듈 성급한 불러오기, 이름표에서 기능 하나 빠짐, `vercel.json` 다시 쓰기 어긋남, handler를 대입으로 선언, `api/`에 함수 파일 추가)에서 시험이 실패함을 확인했다.
- 전체 `uv run python -m unittest discover tests`: 758개 통과, 30개 건너뜀(실제 DB·모델 시험).

## 6. 아직 확인하지 못한 것
- **Vercel에서 다시 쓰기가 실제로 동작하는지**(미리보기 배포로 확인한다): `/api/health`가 200인지, `/api/gmail_poll`이 401인지, 크론 주소와 5분 호출이 그대로 되는지.
- Vercel이 함수를 실제로 몇 개로 세는지(배포가 READY인지로만 확인).
- 길잡이 하나에 모든 기능이 들어 있어, 모듈 불러오기가 깨지면 해당 기능만이 아니라 길잡이 import 단계부터 깨질 수 있다(지금은 이름별로 늦게 불러와서 한 기능의 불러오기 오류는 그 기능의 응답에만 영향을 준다).
- 함수 하나에 모든 기능의 최대 실행 시간 설정이 같다(지금은 따로 정하지 않아 이전과 같다).
