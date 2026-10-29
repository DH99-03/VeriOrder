"""배포한 주소를 읽기만 해서 점검한다. 로그인 정보나 키는 보내지 않는다(조각 20, 배포 뒤 스모크 점검).

실행: py scripts/smoke_check.py                                   # 운영 주소(https://veriorder.vercel.app)
      py scripts/smoke_check.py https://<다른 주소>               # 미리보기 등 다른 배포
      py scripts/smoke_check.py http://localhost:3000 --api-base http://localhost:8000   # 로컬(화면 3000, 서버 함수 8000)

"로그인 없이는 아무것도 안 보인다", "개발용 로그인이 운영에 없다", "서버 함수가 올라갔고 인증 없이는 거절한다"를 본다.
실패가 하나라도 있으면 종료 코드 1이다. 로컬에서 gmail_connect_start가 500이면 GOOGLE_OAUTH_* 환경변수가 없어서다(운영에서는 401이어야 한다).
"""
import argparse
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

DEFAULT_BASE = "https://veriorder.vercel.app"
REDIRECTS = (302, 303, 307, 308)
# 시험 자료(가짜) 접수함에만 있는 글자. 로그인 없이 응답에 보이면 안 된다.
LEAK_MARKERS = ("가상식당 구매팀", "sample.example")
DEV_LOGIN_TEXTS = ("임시용 로그인", "개발용 로그인")


@dataclass(frozen=True)
class Check:
    name: str
    path: str
    statuses: tuple[int, ...]
    method: str = "GET"
    api: bool = False
    has: tuple[str, ...] = ()
    lacks: tuple[str, ...] = ()
    to_login: bool = False  # 3xx로 /login에 보내거나, 본문에 Next.js의 이동 표시(NEXT_REDIRECT)로 /login이 있어야 한다
    location_has: str | None = None


def _page(path: str) -> Check:
    return Check(f"로그인 없이 {path}", path, (200, *REDIRECTS), lacks=LEAK_MARKERS, to_login=True)


CHECKS = (
    Check("서버 함수 상태 확인", "/api/health", (200,), api=True, has=("ok",)),
    Check("없는 서버 함수는 404", "/api/nothing", (404,), api=True),
    Check("챗봇은 로그인 없이 거절", "/api/chat", (401,), method="POST", api=True),
    Check("메일 업로드는 로그인 없이 거절", "/api/mail_upload", (401,), method="POST", api=True),
    Check("승인·반려는 로그인 없이 거절", "/api/request_decide", (401,), method="POST", api=True),
    Check("주문 등록은 로그인 없이 거절", "/api/request_register", (401,), method="POST", api=True),
    Check("합의 저장은 로그인 없이 거절", "/api/agreement_save", (401,), method="POST", api=True),
    Check("Gmail 연결 시작은 로그인 없이 거절", "/api/gmail_connect_start", (401,), method="POST", api=True),
    Check("단가 카드는 로그인 없이 거절", "/api/price_card", (401,), api=True),
    Check("Gmail 수신은 비밀 없이 거절", "/api/gmail_poll", (401,), api=True),
    Check("로그인 화면에 구글 로그인이 있고 개발용 로그인은 없다", "/login", (200,), has=("Google로 로그인",), lacks=DEV_LOGIN_TEXTS),
    Check("구글 로그인 돌아오는 주소는 코드 없이 로그인으로 돌려보낸다", "/auth/callback", REDIRECTS, location_has="/login?e=failed"),
    *(_page(path) for path in ("/inbox", "/inbox/00000000-0000-0000-0000-000000000000", "/approvals", "/orders", "/admin", "/analysis", "/settings", "/home", "/more")),
    Check("주문 내보내기는 로그인 없이 거절", "/orders/export", (401, 403, *REDIRECTS), lacks=LEAK_MARKERS),
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # 이동을 따라가지 않고 3xx 응답 자체를 본다


def fetch(url: str, method: str, timeout: float) -> tuple[int, dict[str, str], str]:
    data = b"{}" if method == "POST" else None
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        response = urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        response = error
    return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read().decode("utf-8", "replace")


def _redirects_to_login(status: int, location: str, body: str) -> bool:
    # 본문에 "/login" 글자만 있는 것은 로그아웃 링크나 번들 경로일 수 있어 이동으로 보지 않는다. Next.js는 이동을 200 응답 안의 NEXT_REDIRECT 표시로 흘려 보내기도 한다
    return (status in REDIRECTS and "/login" in location) or "NEXT_REDIRECT;replace;/login" in body


def evaluate(check: Check, status: int, headers: dict[str, str], body: str) -> list[str]:
    problems = []
    if status not in check.statuses:
        problems.append(f"상태 {status}(기대 {'·'.join(map(str, check.statuses))})")
    problems += [f"응답에 있어야 할 글자가 없음: {text}" for text in check.has if text not in body]
    problems += [f"응답에 있으면 안 되는 글자가 있음: {text}" for text in check.lacks if text in body]
    location = headers.get("location", "")
    if check.to_login and not _redirects_to_login(status, location, body):
        problems.append("로그인으로 보내지 않음(3xx 이동이나 NEXT_REDIRECT 표시가 없음)")
    if check.location_has and check.location_has not in location:
        problems.append(f"이동 주소에 {check.location_has}가 없음")
    return problems


def run(base: str, api_base: str, timeout: float = 15.0, out=print) -> int:
    failures = 0
    for check in CHECKS:
        url = (api_base if check.api else base).rstrip("/") + check.path
        try:
            status, headers, body = fetch(url, check.method, timeout)
            problems = evaluate(check, status, headers, body)
        except Exception as error:  # 연결 실패·시간 초과. 주소와 원인 종류만 보인다
            problems = [f"연결하지 못함({type(error).__name__})"]
        failures += bool(problems)
        out(f"{'실패' if problems else '통과'}  {check.method} {check.path}  {check.name}" + (f"\n      → {'; '.join(problems)}" if problems else ""))
    out(f"\n통과 {len(CHECKS) - failures} / 실패 {failures} (전체 {len(CHECKS)}개). 대상 {base}")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="배포 주소 스모크 점검")
    parser.add_argument("base", nargs="?", default=DEFAULT_BASE, help="화면 주소(기본: 운영)")
    parser.add_argument("--api-base", help="서버 함수 주소(기본: 화면 주소와 같음)")
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    return run(args.base, args.api_base or args.base, args.timeout)


if __name__ == "__main__":
    sys.exit(main())
