import hmac
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable, Collection, Sequence
from datetime import date, datetime, timedelta, timezone
from typing import Any

from vibecoding_project.adapters.fx_metal_sources import FrankfurterSource, MetalchartsHistorySource, MetalchartsSource
from vibecoding_project.adapters.http_json import HttpGet, get_json
from vibecoding_project.adapters.kamis_source import KamisSource
from vibecoding_project.adapters.supabase_market_store import SupabaseMarketStore
from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.domain.market import MarketReading
from vibecoding_project.domain.market_collect import MarketSource, MarketStore, SourceError, Target, collect

Setting = Callable[[str], str | None]
KST = timezone(timedelta(hours=9))  # 한국 시장 기준일에 맞춘다. 서버(Vercel)는 UTC라 date.today()를 쓰면 하루가 어긋난다


def today_kst() -> date:
    return datetime.now(KST).date()


def is_authorized(authorization: str | None, cron_secret: str | None) -> bool:
    """크론 호출 확인. 비밀이 설정되지 않았으면 아무도 통과시키지 않는다(열어 두는 것보다 안전하다)."""
    if not cron_secret or not authorization:
        return False
    return hmac.compare_digest(authorization.encode(), f"Bearer {cron_secret}".encode())


class Prefetched:
    """출처의 모든 품목을 동시에 받아 두고 하나씩 돌려준다. 호출이 많은 KAMIS가 서버 함수 제한시간에 걸리지 않게 한다."""

    def __init__(self, source: MarketSource, workers: int = 4) -> None:
        self.name, self._source, self._workers = source.name, source, workers
        self._targets = list(source.targets())
        self._results: dict[str, Sequence[MarketReading] | SourceError] | None = None

    def _load(self) -> dict[str, Sequence[MarketReading] | SourceError]:
        if self._results is None:  # 만들 때가 아니라 처음 쓸 때 받는다
            with ThreadPoolExecutor(max_workers=self._workers) as pool:
                futures = [pool.submit(self._safe, self._source, t) for t in self._targets]
            self._results = {t.item_code: f.result() for t, f in zip(self._targets, futures)}
        return self._results

    @staticmethod
    def _safe(source: MarketSource, target: Target) -> Sequence[MarketReading] | SourceError:
        try:
            return source.fetch(target)
        except SourceError as error:
            return error
        except Exception:  # noqa: BLE001 - 품목 하나의 뜻밖의 오류가 나머지 수집을 멈추지 않게 한다. 원문은 키가 섞일 수 있어 남기지 않는다
            return SourceError("예상하지 못한 오류가 났습니다")

    def targets(self) -> Sequence[Target]:
        return self._targets

    def fetch(self, target: Target) -> Sequence[MarketReading]:
        result = self._load()[target.item_code]
        if isinstance(result, SourceError):
            raise result
        return result


# 기준가는 최근 3일, 추이는 최근 30개 기준일이면 되므로 KAMIS는 90일(약 분기)이면 충분하다. 365일은 응답이 90초까지 늘어지고
# 쓸 곳이 없다. 환율은 한 번에 366일이 오고 비용이 없어 1년을 받는다. 금속은 무료 계정이 30일까지다.
KAMIS_HISTORY_DAYS = 90
FX_HISTORY_DAYS = 365


def build_sources(setting: Setting, rest: SupabaseRest, http_get: HttpGet = get_json, *,
                  history: bool = False) -> tuple[list[MarketSource], list[str]]:
    """설정이 있는 출처만 만든다. 설정이 없는 출처 이름은 건너뛴 목록으로 돌려준다.

    history가 참이면 최신 값 대신 과거 이력을 받는 출처를 만든다(과거 채우기, 분석에 쓸 시계열을 쌓는다).
    """
    sources: list[MarketSource] = [FrankfurterSource(http_get, days=FX_HISTORY_DAYS if history else None, today=today_kst)]
    skipped: list[str] = []
    if key := setting("METALCHARTS_API_KEY"):
        sources.append(MetalchartsHistorySource(key, http_get=http_get) if history else MetalchartsSource(key, http_get=http_get))
    else:
        skipped.append("metalcharts")
    cert_key, cert_id = setting("KAMIS_CERT_KEY"), setting("KAMIS_CERT_ID")
    if cert_key and cert_id:
        # 이력은 응답이 느려질 수 있어 재시도를 늘리고 동시 호출을 줄인다. 하루 수집은 제한시간 때문에 짧게 유지한다
        options = {"days": KAMIS_HISTORY_DAYS, "retries": 3} if history else {}
        patient = (lambda url, headers: get_json(url, headers, timeout=60)) if history and http_get is get_json else http_get
        kamis = KamisSource(kamis_targets(rest), cert_key, cert_id, http_get=patient, today=today_kst, **options)
        sources.append(Prefetched(kamis, workers=2 if history else 4))
    else:
        skipped.append("kamis")
    return sources, skipped


def kamis_targets(rest: SupabaseRest) -> Sequence[Target]:
    rows = rest.select("product_market_map", source="eq.kamis", select="item_code,market_unit", order="item_code.asc")
    unique = {r["item_code"]: f"원/{r['market_unit']}" for r in rows}  # 같은 코드를 여러 상품이 쓰면 한 번만 부른다
    return [Target(code, unit) for code, unit in unique.items()]


def run_collection(setting: Setting, *, store: MarketStore | None = None, http_get: HttpGet = get_json,
                   rest: SupabaseRest | None = None, history: bool = False,
                   only: Collection[str] | None = None) -> dict[str, Any]:
    """로컬 스크립트와 Vercel 크론이 같이 쓰는 한 번의 수집. 결과 요약에는 비밀이 들어가지 않는다.

    only를 주면 그 이름의 출처만 부른다(예: 이미 채운 출처의 호출 한도를 아끼려고 {"kamis"}만).
    """
    url, secret = setting("NEXT_PUBLIC_SUPABASE_URL"), setting("SUPABASE_SERVICE_ROLE_KEY")
    if rest is None:
        if not url or not secret:
            raise RuntimeError("Supabase 주소와 서버 키 설정이 없습니다.")
        rest = SupabaseRest(url, secret)
    sources, skipped = build_sources(setting, rest, http_get, history=history)
    if only is not None:
        sources = [s for s in sources if s.name in only]
    report = collect(sources, store or SupabaseMarketStore(rest), today=today_kst())
    return {"saved": report.saved, "empty": report.empty, "failed": report.failed, "skipped": skipped}
