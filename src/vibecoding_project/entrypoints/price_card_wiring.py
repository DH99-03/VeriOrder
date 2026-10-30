from vibecoding_project.adapters.keepalive_transport import KeepAliveTransport
from vibecoding_project.adapters.supabase_market_store import SupabaseMarketStore
from vibecoding_project.adapters.supabase_price_card_source import SupabasePriceCardSource
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.entrypoints.auth import Caller
from vibecoding_project.entrypoints.composition import _DB_NAMES, _login_check, _required
from vibecoding_project.entrypoints.http import Setting
from vibecoding_project.entrypoints.price_card import PriceCardDependencies


def price_card_dependencies(setting: Setting) -> PriceCardDependencies:
    """합의 단가는 사용자 토큰으로, 설정·시세는 서버 키로 읽는 묶음을 만든다."""
    values = _required(setting, _DB_NAMES)
    url, anon = values["NEXT_PUBLIC_SUPABASE_URL"], values["NEXT_PUBLIC_SUPABASE_ANON_KEY"]
    transport = KeepAliveTransport()  # 한 요청에서 읽기를 여러 번 하므로 연결을 다시 쓴다(분석 화면 속도)
    rest = SupabaseRw(url, values["SUPABASE_SERVICE_ROLE_KEY"], transport=transport)

    def source_for(caller: Caller) -> SupabasePriceCardSource:
        view = SupabaseRw(url, anon, user_jwt=caller.token, transport=transport)
        return SupabasePriceCardSource(view, rest, SupabaseMarketStore(rest))

    return PriceCardDependencies(_login_check(values, rest), source_for)
