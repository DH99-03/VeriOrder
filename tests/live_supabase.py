"""실제 DB에 겨루는 시험의 공통 준비. RUN_LIVE_SUPABASE=1일 때만 돌고, 시험용 프로젝트가 아니면 거부한다."""
import os
import unittest
from pathlib import Path

from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.adapters.supabase_rw import SupabaseRw

DEV_REF = "yamanitwmqjxfoekgaxn"  # order-mail-dev. 팀 DB(VeriOrder)에는 시험 자료를 쓰지 않는다
ROOT = Path(__file__).resolve().parents[1]

LIVE = os.environ.get("RUN_LIVE_SUPABASE") == "1"
URL = read_setting("NEXT_PUBLIC_SUPABASE_URL", ROOT) if LIVE else None
KEY = read_setting("SUPABASE_SERVICE_ROLE_KEY", ROOT) if LIVE else None

skip_unless_live = unittest.skipUnless(LIVE and URL and KEY, "RUN_LIVE_SUPABASE=1과 .env의 URL·서버 키가 있을 때만 실행한다")


def _guard() -> None:
    if DEV_REF not in (URL or ""):
        raise RuntimeError(f"시험용 프로젝트({DEV_REF})가 아닌 DB입니다. .env의 NEXT_PUBLIC_SUPABASE_URL을 확인해 주세요.")


def dev_client() -> SupabaseRest:
    _guard()
    return SupabaseRest(URL, KEY)


def dev_client_rw() -> SupabaseRw:
    _guard()
    return SupabaseRw(URL, KEY)
