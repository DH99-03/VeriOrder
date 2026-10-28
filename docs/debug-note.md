# 디버그 노트

머지 뒤에 드러난 오류와 QA에서 찾은 열린 결함을 남긴다(`CLAUDE.md` 7장). 한 건마다 증상, 원인, 고친 방법, 다시 생기지 않게 한 것, 확인하지 못한 것을 적는다. 예전 기록은 지우지 않는다.

## 1. 해결한 오류

### 2026-10-28 운영에서 서버 함수 6개가 404였다 (PR #100)

| 항목 | 내용 |
|---|---|
| 증상 | Vercel 운영 주소에서 `/api/mail_upload`, `request_decide`, `request_register`, `gmail_connect_start`가 404(동현 확인). 같은 방식인 `agreement_save`, `chat`도 해당. 같은 때 `health`는 200, `gmail_poll`·`collect_market`·`price_card`는 401, `gmail_connect_callback`은 302로 정상 |
| 원인 | Vercel은 소스에서 `class handler(BaseHTTPRequestHandler)`라는 선언을 글자 그대로 찾아 함수로 만든다. `handler = make_handler(...)`처럼 **대입한 파일은 조용히 건너뛴다**(오류 없이 배포는 되고 404만 난다). 로컬 시험과 단위 시험은 모두 통과해서 잡지 못했다 |
| 고친 방법 | `entrypoints/http.py`의 `make_handler`를 없애고 공용 `serve_request`를 두었다. 6개 `api/*.py`는 각 파일에 `class handler(BaseHTTPRequestHandler)`를 직접 쓰고 `serve_request`를 부른다 |
| 다시 생기지 않게 | `tests/test_api_functions.py`: 모든 `api/*.py`에 클래스 선언이 글자 그대로 있는지(AST) 확인하고, 실제로 서버를 띄워 GET이 404가 아닌 JSON(POST 전용은 405)인지 본다. `docs/decisions.md`에 결정 기록 |
| 확인하지 못한 것 | **Vercel이 실제로 6개를 함수로 인식하는지**는 배포해야 알 수 있다. 동현이 미리보기에서 `GET /api/mail_upload`가 405 JSON인지, 머지 뒤 운영에서 6개를 읽기 전용으로 확인하기로 했다(QA 사람 확인 H-2) |

## 2. 열린 결함 (QA에서 찾음, 고치지 않음)

출처: `docs/qa/QA_chatbot_20261028.xlsx`(챗봇, 2026-10-28). 아래는 모두 `Fail`로 기록했고 고치는 PR은 아직 없다.

| ID | 증상 | 원인(확인한 것) | 고칠 곳 | 상태 |
|---|---|---|---|---|
| D-1 | 패널을 Esc로 닫으면 포커스가 사라진다(`document.activeElement`가 body) | 닫을 때 열기 버튼으로 포커스를 돌려주지 않음 | `web/features/chat/ChatDrawer.tsx` | 해결(PR #118, 가짜 응답과 브라우저로 확인. QA 시트는 다음 재수행 때 갱신) |
| D-2 | 이전 값이 있는 답이 한 문단으로 붙어 읽기 어렵다 | 서버 답의 줄바꿈이 화면에서 접힌다 | `web/features/chat/chat.css`(`.chat-bot p`에 `white-space: pre-line`) | 해결(PR #118, 가짜 응답과 브라우저로 확인. QA 시트는 다음 재수행 때 갱신) |
| D-3 | 근거 링크 이름이 모두 "이전 합의 근거 메일"이라 서로 구분되지 않는다(스크린 리더·키보드) | 서버 `sources[].label`이 값과 상관없이 같은 문구 | 서버 라벨에 값·순번을 붙이거나 보여 줄 이전 합의 수를 제한(`api-flow.md` 5장). **결정 필요** | 열림 |
| D-4 | 같은 메일이 근거로 두 번 이상 나오면 React 중복 key 오류가 나고 항목이 빠지거나 겹칠 수 있다 | key를 `mail-<메일 id>`로 만들어 같은 메일이 겹침. 한 메일에 단가·수량 합의가 함께 있으면 실제로도 생긴다 | `ChatDrawer.tsx`의 key에 순번 포함 | 해결(PR #118, 가짜 응답과 브라우저로 확인. QA 시트는 다음 재수행 때 갱신) |
| D-5 | 새 문장 22개에서 실제 모델 정확도 18/22(`G3`, `G4`, `G6`, `G22`) | 분류 프롬프트가 "확정 여부", "납품 요일·주기", "기억형 과거형"을 잘못 나눔 | `claude_classifier.py` 프롬프트 | PR #111(머지 대기)에서 세 번째 새 세트 15~16 → 20/22. 품목 이름 오타("대팍")는 별개로 남음 |

D-1, D-2, D-4는 챗봇 화면(한솔) 코드의 작은 수정이라 한 PR로 묶어 고칠 수 있다. D-3은 서버 응답을 바꾸는 일이라 화면 담당(지현)과 함께 정한다.

## 3. 시험 환경에서 겪은 것 (제품 오류 아님)

- **개발 DB 시험 사용자 토큰:** `tests/live_supabase.py`의 `ensure_login`은 실행할 때마다 시험 사용자의 비밀번호를 새로 정한다. 같은 사용자로 서버 두 개를 거의 동시에 띄우면 앞의 토큰이 무효가 되어 401이 난다. 한 프로세스에서 필요한 서버를 모두 띄우면 피할 수 있다(2026-10-28 QA에서 겪음).
- **한솔의 PR에서 Vercel 체크가 빨간 것:** 코드 오류가 아니라 한솔 계정이 팀 Vercel 프로젝트에 접근 권한이 없어서다. 그래서 한솔의 PR은 배포 미리보기 확인이 없고 배포 확인은 동현이 한다(`decisions.md` 2026-10-28 항목).

## 4. 로컬에서 챗봇이 동작한 이유와 겪은 것 (2026-10-28~29, 동현, 배포 한도 때문에 로컬에서 확인)

### 4-1. 로컬에서 챗봇이 어떻게 동작했나

| 항목 | 내용 |
|---|---|
| 구조 | 화면은 Next.js(`npm run dev`)이고 `/api/chat` 같은 서버 함수는 Python이다. `npm run dev`는 Python 함수를 실행하지 않아서 로컬에서는 `/api/chat`이 404다. Vercel에서는 `vercel.json`의 `rewrites`가 모든 `/api/<이름>`을 `api/index.py`로 보내서 같은 주소가 동작한다 |
| 로컬에서 동작시킨 방법 | ① `api/index.py`의 `handler`를 `ThreadingHTTPServer`로 8000번 포트에 띄웠다(아래 4-3). ② 화면 서버를 `CHAT_API_ORIGIN=http://localhost:8000`으로 띄웠다. `web/features/chat/actions.ts`가 이 값이 있으면 그 주소로 `/api/chat`을 보낸다 |
| 같이 쓰이는 것 | `.env`의 Supabase 값과 모델 키. 즉 로컬에서도 **운영과 같은 DB 하나**(VeriOrder)를 읽고, 질문마다 모델을 실제로 부른다. 로그인 토큰은 화면 서버가 쿠키 `sb-access-token`에서 읽어 `Authorization`에 실어 보낸다 |
| 확인한 것 | 가짜 토큰으로 `/api/chat`을 부르면 401과 "토큰이 올바르지 않습니다"가 나온다(로그인 확인 단계까지 정상). 서버 키(행 단위 권한을 건너뜀)로 같은 질문을 읽으면 "가상식당 양파 현재 합의 단가: 1,200원"이 나온다(분류 `current_value`, 이름 찾기 `ready`, 조회 `found=True`) |
| 확인하지 못한 것 | **운영(Vercel)에서도 같은지.** 로컬 확인은 운영 확인이 아니다. 특히 `api/index.py` 길잡이와 함수 12개 제한이 풀렸는지는 배포해 봐야 안다(1장 첫 항목, PR #100과 같은 종류의 문제가 운영에서만 드러날 수 있다) |

### 4-2. 로컬에서 겪은 문제 세 가지

| 증상 | 원인 | 조치 | 다시 생기지 않게 |
|---|---|---|---|
| 챗봇이 "답을 가져오지 못했어요"(25ms 만에 실패) | 로컬 실행 파일이 `.env`의 값을 읽을 때 큰따옴표만 벗겼다. 값이 작은따옴표로 감싸여 있어 Supabase 주소가 `'https://…`로 읽혔고 `unknown url type`이 났다. Python 서버는 오류 원인을 응답에 담지 않으므로(키·주소 보호) 500만 보였다. **프로젝트 코드의 결함이 아니다**(Next.js는 따옴표를 알아서 벗긴다) | 따옴표 두 종류를 모두 벗기게 고쳤다 | 로컬 실행 파일의 `.env` 읽기에서 따옴표를 벗긴다(4-3). 원인을 못 찾을 때는 `chat_dependencies`와 `chat`을 서버 밖에서 직접 불러 예외 종류만 출력하면 된다 |
| 챗봇이 "확인할 수 없음: 저장된 합의에서 찾지 못했습니다" | 합의는 `agreements_read` 정책(마이그레이션 14)이 **기록한 본인(`recorded_by`)만** 보이게 한다. 로그인한 계정이 합의를 기록한 계정과 달랐다. 시연 데이터를 동현의 구글 계정(`7396a03a`)에 넣었는데 동현의 다른 계정(`58ed2891`, 이메일과 구글이 한 계정으로 합쳐짐)으로 로그인했다. 설계대로 동작한 것이다 | `58ed2891` 계정에도 가상 합의 4건과 접수 2건을 SQL로 넣었다(합의 저장 화면이 아직 `main`에 없어 서버 함수나 SQL로만 넣을 수 있다) | 챗봇 시험 전에 `select recorded_by, count(*) from agreements group by 1`로 **로그인할 계정에 합의가 있는지** 먼저 본다. 계정마다 데이터가 따로 필요하다(IA 결정 8, 팀 안건) |
| Gmail로 받은 12건이 어느 로그인 계정에서도 안 보인다 | 12건의 담당자(`owner_id`)가 로그인한 적 없는 이메일 계정(`580613e0`)이다. 환경변수 `GMAIL_OWNER_PROFILE_ID`가 그 계정을 가리켰던 것으로 **추정**한다(값은 읽을 수 없어 확인 못 함). 담당자 변경은 DB 규칙(`guard_request_owner`)이 막는다 | 기존 12건은 옮기지 않는다. 앞으로의 수신은 `GMAIL_OWNER_PROFILE_ID`를 로그인 계정 id로 바꿔 받는다(배포 뒤 적용) | 환경변수 메일함의 담당자는 **실제로 로그인하는 계정**이어야 한다. 사용자별 Gmail 연결(S-11)을 쓰면 연결한 사람이 담당자가 된다 |

- **화면은 아직 가짜 데이터를 읽는다.** 접수함·승인·주문·홈·분석·관리자 화면은 `web/data/mock*.ts`(메모리 가짜 데이터)를 읽고 사용자 구분이 없다. 챗봇만 실제 DB를 읽는다. 그래서 가짜 화면과 진짜 챗봇이 어긋나 보인다. 화면을 DB에 연결하는 일은 지현이 맡는다(PR 분리 제안).
- **로컬에서 `Date.now()` 오류 로그:** 개발 서버가 `/inbox`를 미리 만들 때 `Date.now()`를 쓴다는 경고를 낸다. 화면은 200이고 `npm run build`는 통과했다. 지현 화면 코드이며 원인 위치는 확인하지 못했다.

### 4-3. 로컬 실행 파일 (저장소에는 넣지 않음)

팀원이 같은 방식으로 로컬에서 챗봇을 확인하려면 아래를 `scripts/dev_api.py`로 저장해 쓸 수 있다(필요하면 저장소에 넣는 PR을 별도로 올린다).

```python
"""로컬 시험용: api/index.py를 8000번 포트에서 띄운다(Vercel의 /api/<이름> 다시 쓰기를 흉내 낸다). 값은 출력하지 않는다."""
import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "src"))

for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, _, value = line.partition("=")
    os.environ.setdefault(key.strip(), value.strip().strip("\"'").strip())  # 값이 따옴표로 감싸여 있어도 읽는다

from index import handler  # noqa: E402


class LoggingHandler(handler):
    def log_message(self, format, *args):
        print(f"{self.command} {self.path.split('?')[0]} -> {args[1] if len(args) > 1 else '?'}", flush=True)  # 경로와 상태 코드만


if __name__ == "__main__":
    print("local python server: http://localhost:8000", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8000), LoggingHandler).serve_forever()
```

실행: 터미널 하나에서 `.venv/Scripts/python.exe scripts/dev_api.py`, 다른 터미널에서 PowerShell은 `$env:CHAT_API_ORIGIN="http://localhost:8000"; npm run dev`(bash는 `CHAT_API_ORIGIN=http://localhost:8000 npm run dev`). 주의할 점은 두 가지다. 이 서버는 운영 DB와 모델 키를 쓰므로 질문은 가상 자료만 하고, 모델 호출 비용이 조금 든다.
