import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler

Setting = Callable[[str], str | None]


@dataclass(frozen=True)
class HttpRequest:
    method: str
    headers: Mapping[str, str]  # 이름은 소문자
    body: bytes
    setting: Setting  # 환경변수 읽기. 시험에서는 가짜를 넣는다


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: dict


class HttpError(Exception):
    """사용자에게 그대로 보여 줘도 되는 거부 사유(위치·원인·해결 힌트)와 상태 코드."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


def json_body(request: HttpRequest) -> dict:
    """JSON 객체 본문을 읽는다. 아니면 400(위치·원인·해결 힌트)."""
    try:
        body = json.loads(request.body)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise HttpError(400, "요청 본문을 읽지 못했습니다. 원인: JSON 객체가 아닙니다. 해결: 화면이 보내는 값의 형식(docs/features/api-flow.md)을 확인해 주세요.")
    return body


def dispatch(handle: Callable[[HttpRequest], HttpResponse], request: HttpRequest) -> HttpResponse:
    try:
        return handle(request)
    except HttpError as error:
        return HttpResponse(error.status, {"error": error.message})
    except Exception:  # 키·주소가 섞일 수 있어 원인 문구는 응답과 로그에 남기지 않는다
        return HttpResponse(500, {"error": "서버에서 처리하지 못했습니다. 잠시 뒤 다시 시도해 주세요."})


def make_handler(handle: Callable[[HttpRequest], HttpResponse], setting: Setting) -> type[BaseHTTPRequestHandler]:
    """Vercel 서버 함수가 찾는 `handler` 클래스를 만든다. 입출력만 하고 판단은 handle이 한다."""

    class Handler(BaseHTTPRequestHandler):
        def _serve(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            headers = {name.lower(): value for name, value in self.headers.items()}
            response = dispatch(handle, HttpRequest(self.command, headers, self.rfile.read(length), setting))
            data = json.dumps(response.body, ensure_ascii=False).encode("utf-8")
            self.send_response(response.status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_DELETE = _serve

        def log_message(self, format, *args):
            return

    return Handler
