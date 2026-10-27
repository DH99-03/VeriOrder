from dataclasses import dataclass

from vibecoding_project.domain.extraction import SourceRef


class AttachmentReadError(ValueError):
    """위치(파일 이름)·원인·해결 힌트를 함께 담은 첨부 읽기 오류."""


@dataclass(frozen=True)
class TextChunk:
    """첨부에서 읽은 글자 한 덩어리와 그 위치(엑셀은 셀, PDF는 쪽)."""

    source: SourceRef
    text: str
