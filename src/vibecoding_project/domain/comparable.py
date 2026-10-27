"""두 주문(원 주문과 새 메일)을 같은 모양으로 맞춰 바뀐 곳을 찾는다.

수정 메일은 '언급한 줄만 바뀐다'고 본다(spec 가정): 새 메일에 없는 줄·칸은 그대로 두고,
새 메일에 값이 있고 원 주문과 다른 곳만 변경으로 센다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from vibecoding_project.domain.catalog import Product
from vibecoding_project.domain.matching import normalize_key
from vibecoding_project.domain.normalize import NormalizedOrder
from vibecoding_project.domain.orders import OrderVersion

HEADER_FIELDS = ("po_number", "ship_to", "desired_date", "currency")


@dataclass(frozen=True)
class ComparableLine:
    key: str  # 상품 id. 상품으로 매칭하지 못했으면 'name:' + 정규화한 품명
    label: str  # 화면에 보일 이름
    quantity: Decimal | None
    unit: str | None
    unit_price: Decimal | None


@dataclass(frozen=True)
class ComparableOrder:
    header: dict[str, str | None]
    lines: tuple[ComparableLine, ...]


@dataclass(frozen=True)
class Change:
    scope: str  # "header" | "line"
    kind: str  # "changed" | "added"
    key: str
    label: str
    field: str | None
    before: str | None
    after: str | None


def from_normalized(order: NormalizedOrder, products: Sequence[Product | None]) -> ComparableOrder:
    lines = tuple(
        ComparableLine(
            key=product.id if product else f"name:{normalize_key(line.product_name or '')}",
            label=product.name if product else (line.product_name or ""),
            quantity=line.quantity,
            unit=line.unit,
            unit_price=line.unit_price,
        )
        for line, product in zip(order.lines, products, strict=True)
    )
    header = {
        "po_number": _clean(order.po_number),
        "ship_to": _clean(order.ship_to),
        "desired_date": order.desired_date.isoformat() if order.desired_date else None,
        "currency": order.currency,
    }
    return ComparableOrder(header, lines)


def from_order_version(version: OrderVersion, names: Mapping[str, str]) -> ComparableOrder:
    lines = tuple(
        ComparableLine(item.product_id, names.get(item.product_id, item.product_id), item.quantity, item.unit, item.unit_price)
        for item in version.items
    )
    header = {
        "po_number": _clean(version.header.po_number),
        "ship_to": _clean(version.header.ship_to),
        "desired_date": version.header.desired_date.isoformat() if version.header.desired_date else None,
        "currency": version.header.currency,
    }
    return ComparableOrder(header, lines)


def diff_orders(old: ComparableOrder, new: ComparableOrder) -> tuple[Change, ...]:
    changes: list[Change] = []
    for name in HEADER_FIELDS:
        value = new.header.get(name)
        if value is not None and value != old.header.get(name):
            changes.append(Change("header", "changed", name, name, name, old.header.get(name), value))
    unused = list(range(len(old.lines)))
    for line in new.lines:
        match = next((i for i in unused if old.lines[i].key == line.key), None)
        if match is None:
            changes.append(Change("line", "added", line.key, line.label, None, None, _describe(line)))
            continue
        unused.remove(match)
        changes.extend(_line_changes(old.lines[match], line))
    return tuple(changes)


def _line_changes(old: ComparableLine, new: ComparableLine) -> list[Change]:
    found = []
    for name in ("quantity", "unit", "unit_price"):
        before, after = getattr(old, name), getattr(new, name)
        if after is not None and after != before:
            found.append(
                Change("line", "changed", new.key, new.label, name, None if before is None else str(before), str(after))
            )
    return found


def _describe(line: ComparableLine) -> str:
    parts = ("" if line.quantity is None else str(line.quantity), line.unit or "")
    return " ".join(part for part in parts if part)


def _clean(text: str | None) -> str | None:
    return text.strip() if text and text.strip() else None
