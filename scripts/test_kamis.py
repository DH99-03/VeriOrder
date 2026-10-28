"""KAMIS 오픈API 시험 호출 (F17, 식자재 도매 시세).

실행: py scripts/test_kamis.py --codes --find 양파,대파 [--save 경로]   # 15번 코드표(호출 1회)
      py scripts/test_kamis.py --wholesale --item 245 --kind 00 --rank 04 [--days 7] [--region 1101]
                                                                       # 16번 일별 품목별 도매(호출 1회)
      py scripts/test_kamis.py --selftest                              # 키·인터넷 없이 자체 점검

키(KAMIS_CERT_KEY)와 요청자 ID(KAMIS_CERT_ID)는 환경변수 또는 프로젝트 위쪽 폴더의 .env에서 읽는다.
키와 ID는 어디에도 출력하지 않는다. 요청 주소에 키가 실리므로 주소 전체도 출력하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any

HOST = "www.kamis.or.kr/service/price/xml.do"
TIMEOUT_SEC = 20
RESULT_CODES = {"000": "성공", "001": "자료 없음(no data)", "200": "잘못된 요청 변수", "900": "인증 실패"}
CODE_FIELDS = ("itemcode", "itemname", "kindcode", "kindname", "whole_productrankcode", "wholesale_unit",
               "wholesale_unitsize", "countyname", "marketname", "yyyy", "regday", "price")


def parse_env_line(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    name, _, value = line.partition("=")
    return name.strip(), value.strip().strip("'\"")


def find_secret(name: str, start: Path) -> str | None:
    # 작업 폴더(worktree)에서 돌려도 원래 프로젝트 폴더의 .env를 찾도록 위로 올라간다
    value = os.environ.get(name)
    if value:
        return value
    for folder in [start, *start.parents]:
        env_file = folder / ".env"
        if env_file.is_file():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                pair = parse_env_line(line)
                if pair and pair[0] == name and pair[1]:
                    return pair[1]
    return None


def redact(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        text = text.replace(secret, "***") if secret else text
    return text


def build_query(action: str, cert_key: str, cert_id: str, params: dict[str, str]) -> str:
    base = {"action": action, "p_cert_key": cert_key, "p_cert_id": cert_id, "p_returntype": "json"}
    return urllib.parse.urlencode({**base, **params})


def call(query: str, scheme: str) -> tuple[int, Any]:
    request = urllib.request.Request(f"{scheme}://{HOST}?{query}", headers={"User-Agent": "vibecoding-project-test/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SEC) as response:
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as error:
        return error.code, None
    try:
        return status, json.loads(raw)
    except json.JSONDecodeError:
        return status, None


def dict_lists(node: Any) -> list[list[dict[str, Any]]]:
    found = [node] if isinstance(node, list) and node and all(isinstance(item, dict) for item in node) else []
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
    for child in children:
        found += dict_lists(child)
    return found


def find_records(node: Any) -> list[dict[str, Any]]:
    """응답 모양이 문서에 없어서(미확인) 안쪽의 '딕셔너리 목록' 중 가장 긴 것을 레코드로 본다(요청 조건 목록은 짧다)."""
    return max(dict_lists(node), key=len, default=[])


def find_result_code(node: Any) -> str | None:
    if isinstance(node, dict):
        for key in ("error_code", "code"):
            if isinstance(node.get(key), str):
                return node[key]
        for child in node.values():
            found = find_result_code(child)
            if found:
                return found
    if isinstance(node, list):
        for child in node:
            found = find_result_code(child)
            if found:
                return found
    return None


def describe(body: Any) -> None:
    print(f"  응답 최상위: {type(body).__name__}" + (f", 이름 {list(body)[:6]}" if isinstance(body, dict) else ""))
    code = find_result_code(body)
    print(f"  결과 코드: {code} ({RESULT_CODES.get(code, '문서에 없는 코드')})" if code else "  결과 코드: 응답에서 못 찾음(미확인)")


def run_call(args: argparse.Namespace, action: str, params: dict[str, str], secrets: list[str]) -> Any | None:
    cert_key, cert_id = secrets
    status, body = call(build_query(action, cert_key, cert_id, params), args.scheme)
    print(f"  호출 1회 ({args.scheme}), HTTP {status}")
    if body is None:
        print("  JSON으로 읽지 못했습니다. 키·ID가 맞는지, 요청자 ID가 KAMIS 아이디인지 확인해 주세요.")
        return None
    describe(body)
    return body


def show_records(records: list[dict[str, Any]], wanted: list[str], limit: int = 12) -> None:
    rows = [r for r in records if not wanted or any(w in str(r.get("itemname", "")) for w in wanted)]
    print(f"  레코드 {len(records)}개 중 조건에 맞는 {len(rows)}개 (앞 {limit}개만 보임)")
    for row in rows[:limit]:
        print("   ", {k: row[k] for k in CODE_FIELDS if k in row} or row)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--codes", action="store_true")
    parser.add_argument("--wholesale", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--find", default="")
    parser.add_argument("--save", default="")
    parser.add_argument("--item", default="")
    parser.add_argument("--kind", default="")
    parser.add_argument("--rank", default="")
    parser.add_argument("--region", default="1101")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--scheme", default="https", choices=("https", "http"))
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    root = Path(__file__).resolve()
    cert_key, cert_id = find_secret("KAMIS_CERT_KEY", root), find_secret("KAMIS_CERT_ID", root)
    if not cert_key or not cert_id:
        print("KAMIS_CERT_KEY, KAMIS_CERT_ID를 찾지 못했습니다. 프로젝트 폴더의 .env를 확인해 주세요.")
        return 2
    secrets = [cert_key, cert_id]
    if args.codes:
        print("[15번 코드표]")
        body = run_call(args, "productInfo", {}, secrets)
    elif args.wholesale:
        end = date.today()
        params = {"p_startday": str(end - timedelta(days=args.days)), "p_endday": str(end), "p_countrycode": args.region,
                  "p_itemcode": args.item, "p_kindcode": args.kind, "p_productrankcode": args.rank, "p_convert_kg_yn": "Y"}
        print("[16번 일별 품목별 도매]")
        body = run_call(args, "periodWholesaleProductList", params, secrets)
    else:
        parser.print_help()
        return 2
    if body is None:
        return 1
    if args.save:
        Path(args.save).write_text(redact(json.dumps(body, ensure_ascii=False, indent=1), secrets), encoding="utf-8")
        print(f"  응답 원문을 저장했습니다: {args.save}")
    show_records(find_records(body), [w for w in args.find.split(",") if w])
    return 0


def selftest() -> int:
    assert parse_env_line("KAMIS_CERT_ID = abc ") == ("KAMIS_CERT_ID", "abc")
    assert parse_env_line("# 주석") is None
    assert redact("a SECRET b", ["SECRET", ""]) == "a *** b"
    query = build_query("productInfo", "K", "I", {"p_itemcode": "245"})
    assert "action=productInfo" in query and "p_cert_key=K" in query and "p_itemcode=245" in query
    sample = {"condition": [{"x": 1}], "data": {"error_code": "000", "item": [{"itemname": "양파"}]}}
    sample["data"]["item"].append({"itemname": "대파"})
    assert find_records(sample) == [{"itemname": "양파"}, {"itemname": "대파"}]
    assert find_result_code(sample) == "000"
    assert find_records({"data": "001"}) == [] and find_result_code({"data": "001"}) is None
    print("자체 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
