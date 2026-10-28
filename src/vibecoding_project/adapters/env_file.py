import os
from pathlib import Path


def parse_env_line(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    name, _, value = line.partition("=")
    return name.strip(), value.strip().strip("'\"")  # 값에 따옴표가 붙어 있어도 읽는다


def read_setting(name: str, start: Path) -> str | None:
    """환경변수를 먼저, 없으면 start에서 위로 올라가며 찾은 .env에서 읽는다(작업 폴더에서 돌려도 루트의 .env를 찾는다)."""
    value = os.environ.get(name)
    if value:
        return value
    for folder in [start, *start.parents]:
        env_file = folder / ".env"
        if not env_file.is_file():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            pair = parse_env_line(line)
            if pair and pair[0] == name and pair[1]:
                return pair[1]
    return None
