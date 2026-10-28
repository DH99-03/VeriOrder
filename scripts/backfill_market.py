"""과거 시세를 한꺼번에 채운다 (분석 카드의 기준가·편차 추이에 쓸 시계열). 보통 한 번만 돌린다.

실행: py scripts/backfill_market.py            # 받아서 DB(market_readings)에 저장
      py scripts/backfill_market.py --dry-run  # 받기만 하고 저장하지 않는다
      py scripts/backfill_market.py --only=kamis   # 그 출처만(kamis, frankfurter, metalcharts). 이미 채운 출처의 호출을 아낀다

받는 것: KAMIS 16품목 90일(호출 16회), 환율 1년(1회, 비용 없음), 금속 30일(구리·알루미늄 각 1회, weight 2씩 = 월 한도 200에서 4 소모).
기간 근거: 기준가는 최근 3일, 추이는 최근 30개 기준일이면 되어서 KAMIS 90일이면 충분하다(365일은 응답이 90초까지 늘어졌다).
이미 있는 날짜는 값이 갱신될 뿐 줄이 늘지 않는다. 키와 요청 주소는 출력하지 않는다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.adapters.env_file import read_setting  # noqa: E402
from vibecoding_project.adapters.market_job import run_collection  # noqa: E402
from vibecoding_project.adapters.memory_market_store import MemoryMarketStore  # noqa: E402
from vibecoding_project.adapters.supabase_rest import SupabaseError  # noqa: E402

HERE = Path(__file__).resolve()


def main() -> int:
    args = sys.argv[1:]
    dry_run = "--dry-run" in args
    only = {name for arg in args if arg.startswith("--only=") for name in arg.removeprefix("--only=").split(",") if name}
    try:
        result = run_collection(lambda name: read_setting(name, HERE), store=MemoryMarketStore() if dry_run else None,
                                history=True, only=only or None)
    except (RuntimeError, SupabaseError) as error:
        print(f"채우지 못했습니다: {error}")
        return 1
    print(("저장하지 않음(--dry-run). " if dry_run else "저장함. ") + f"읽음 {result['saved']}줄, 내용 없음 {result['empty']}건")
    if result["failed"]:
        print("못 읽은 것:", ", ".join(result["failed"]))
    if result["skipped"]:
        print("설정이 없어 건너뜀:", ", ".join(result["skipped"]))
    return 0 if not result["failed"] else 3


if __name__ == "__main__":
    sys.exit(main())
