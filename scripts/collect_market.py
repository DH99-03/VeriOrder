"""시세·환율 수집을 로컬에서 한 번 실행한다 (조각 16). Vercel 크론(api/collect_market.py)과 같은 코드를 쓴다.

실행: py scripts/collect_market.py            # 받아서 DB(market_readings)에 저장
      py scripts/collect_market.py --dry-run  # 받기만 하고 저장하지 않는다(메모리에만 두고 요약 출력)

설정은 환경변수 또는 프로젝트 위쪽 폴더의 .env에서 읽는다. 키와 요청 주소는 출력하지 않는다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.adapters.env_file import read_setting  # noqa: E402
from vibecoding_project.adapters.memory_market_store import MemoryMarketStore  # noqa: E402
from vibecoding_project.adapters.market_job import run_collection  # noqa: E402
from vibecoding_project.adapters.supabase_rest import SupabaseError  # noqa: E402

HERE = Path(__file__).resolve()


def main() -> int:
    dry_run = "--dry-run" in sys.argv[1:]
    store = MemoryMarketStore() if dry_run else None
    try:
        result = run_collection(lambda name: read_setting(name, HERE), store=store)
    except (RuntimeError, SupabaseError) as error:
        print(f"수집하지 못했습니다: {error}")
        return 1
    print(("저장하지 않음(--dry-run). " if dry_run else "저장함. ") + f"읽음 {result['saved']}줄, 내용 없음 {result['empty']}건")
    if result["failed"]:
        print("못 읽은 것:", ", ".join(result["failed"]))
    if result["skipped"]:
        print("설정이 없어 건너뜀:", ", ".join(result["skipped"]))
    return 0 if not result["failed"] else 3


if __name__ == "__main__":
    sys.exit(main())
