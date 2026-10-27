from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceRef:
    """값이 원문 어디에서 왔는지. kind: body(본문), xlsx(엑셀), pdf. location 예: '3번째 문장', 'Sheet1!B2', '2쪽'."""

    kind: str
    location: str


@dataclass(frozen=True)
class ExtractedField:
    value: str | None
    source: SourceRef | None
    ambiguous: bool = False

    @property
    def needs_review(self) -> bool:
        return self.value is None or self.ambiguous


@dataclass(frozen=True)
class ExtractedLine:
    product_name: ExtractedField
    quantity: ExtractedField
    unit: ExtractedField
    unit_price: ExtractedField


@dataclass(frozen=True)
class ExtractedOrder:
    """spec 3-9 초안 형식. 동현이 필드를 확정하면 이 파일만 고친다."""

    sender_address: ExtractedField
    po_number: ExtractedField
    ship_to: ExtractedField
    desired_date: ExtractedField
    currency: ExtractedField
    lines: tuple[ExtractedLine, ...] = field(default_factory=tuple)
