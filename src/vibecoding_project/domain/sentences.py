import re
from dataclasses import dataclass

# 소수점(1.5)은 자르지 않도록 마침표 뒤에 공백이나 줄 끝이 올 때만 자른다
_BOUNDARY = re.compile(r"(?<=[.!?。])\s+")


@dataclass(frozen=True)
class Sentence:
    index: int
    text: str


def split_sentences(text: str) -> list[Sentence]:
    """본문을 문장으로 나눈다. index는 1부터이며 '근거 위치'(n번째 문장)에 쓴다."""
    pieces: list[str] = []
    for line in text.splitlines():
        pieces.extend(_BOUNDARY.split(line.strip()))
    return [
        Sentence(index, piece)
        for index, piece in enumerate((p for p in pieces if p), start=1)
    ]
