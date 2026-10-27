from dataclasses import dataclass

from vibecoding_project.domain.extraction import SourceRef


@dataclass(frozen=True)
class TextChunk:
    """첨부에서 읽은 글자 한 덩어리와 그 위치(엑셀은 셀, PDF는 쪽)."""

    source: SourceRef
    text: str
