from collections.abc import Collection
from dataclasses import dataclass

from vibecoding_project.adapters.supabase_rest import SupabaseRest, Transport, _send
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.http import HttpError


class AuthError(HttpError):
    pass


@dataclass(frozen=True)
class Caller:
    user_id: str
    role: Role
    token: str  # 사람 대신 DB 함수를 부를 때(승인·반려) 그 사람의 권한으로 판단하게 넘긴다


def authenticate(authorization: str | None, *, url: str, anon_key: str, rest: SupabaseRest,
                 transport: Transport = _send) -> Caller:
    """로그인 토큰을 Supabase에 확인해 사용자와 역할(profiles)을 돌려준다. 토큰이 없거나 거부되면 401, 회원 정보가 없으면 403."""
    token = _bearer(authorization)
    status, user = transport("GET", url.rstrip("/") + "/auth/v1/user", {"apikey": anon_key, "Authorization": f"Bearer {token}"}, None)
    if status != 200 or not isinstance(user, dict) or not user.get("id"):
        raise AuthError(401, "로그인 확인에 실패했습니다. 원인: 토큰이 만료되었거나 올바르지 않습니다. 해결: 다시 로그인해 주세요.")
    rows = rest.select("profiles", id=f"eq.{user['id']}")
    if not rows:
        raise AuthError(403, "회원 정보를 찾지 못했습니다. 원인: 로그인은 되었지만 회원 표에 줄이 없습니다. 해결: 관리자에게 문의해 주세요.")
    return Caller(user["id"], Role(rows[0]["role"]), token)


def require_role(caller: Caller, allowed: Collection[Role], action: str) -> None:
    if caller.role not in allowed:
        raise AuthError(403, f"{caller.role.label} 역할은 {action}할 수 없습니다. 해결: 영업지원팀(일반) 계정으로 진행해 주세요.")


def _bearer(authorization: str | None) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme != "Bearer" or not token.strip():
        raise AuthError(401, "로그인이 필요합니다. 원인: 로그인 토큰이 요청에 없습니다. 해결: 로그인한 뒤 다시 시도해 주세요.")
    return token.strip()
