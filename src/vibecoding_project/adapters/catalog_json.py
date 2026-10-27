import json
from decimal import Decimal, InvalidOperation
from pathlib import Path

from vibecoding_project.domain.catalog import Catalog, Customer, Product


class CatalogFormatError(ValueError):
    """카탈로그 파일에서 읽지 못한 곳(위치), 원인, 해결 힌트를 담는다."""


def load_catalog(products_path: Path, customers_path: Path) -> Catalog:
    products = tuple(_product(raw) for raw in _items(products_path, "products"))
    customers = tuple(_customer(raw) for raw in _items(customers_path, "customers"))
    _no_duplicates([p.id for p in products], "상품", products_path)
    _no_duplicates([c.id for c in customers], "거래처", customers_path)
    return Catalog(products, customers)


def _items(path: Path, key: str) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data[key]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise _error(str(path), f"파일을 읽지 못했거나 '{key}' 목록이 없습니다({type(error).__name__})") from error
    if not isinstance(items, list):
        raise _error(str(path), f"'{key}'가 목록이 아닙니다")
    return items


def _product(raw: dict) -> Product:
    where = f"상품 {raw.get('id', '(id 없음)')}"
    units = _need(raw, "units", where)
    if not isinstance(units, dict) or not units:
        raise _error(where, "units가 비어 있거나 객체가 아닙니다")
    factors = {str(unit): _positive(factor, f"{where}의 units.{unit}") for unit, factor in units.items()}
    base_unit = str(_need(raw, "base_unit", where))
    if factors.get(base_unit) != Decimal(1):
        raise _error(where, f"base_unit '{base_unit}'이 units에 없거나 배수가 1이 아닙니다")
    return Product(
        id=str(_need(raw, "id", where)),
        name=str(_need(raw, "name", where)),
        aliases=tuple(str(alias) for alias in raw.get("aliases", [])),
        base_unit=base_unit,
        units=factors,
        contract_price=_positive(_need(raw, "contract_price", where), f"{where}의 contract_price"),
        category=str(raw.get("category", "")),
    )


def _customer(raw: dict) -> Customer:
    where = f"거래처 {raw.get('id', '(id 없음)')}"
    return Customer(
        id=str(_need(raw, "id", where)),
        name=str(_need(raw, "name", where)),
        aliases=tuple(str(alias) for alias in raw.get("aliases", [])),
        sender_addresses=tuple(str(address) for address in _need(raw, "sender_addresses", where)),
        currency=str(_need(raw, "currency", where)),
        delivery_address=str(raw.get("delivery_address", "")),
        order_format=str(raw.get("order_format", "")),
    )


def _need(raw: dict, key: str, where: str):
    if key not in raw:
        raise _error(where, f"'{key}' 칸이 없습니다")
    return raw[key]


def _positive(value, where: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise _error(where, f"숫자가 아닙니다({value!r})") from error
    if isinstance(value, bool) or not number.is_finite() or number <= 0:
        raise _error(where, f"0보다 큰 숫자여야 합니다({value!r})")
    return number


def _no_duplicates(ids: list[str], label: str, path: Path) -> None:
    repeated = sorted({item for item in ids if ids.count(item) > 1})
    if repeated:
        raise _error(str(path), f"{label} id가 겹칩니다: {', '.join(repeated)}")


def _error(where: str, cause: str) -> CatalogFormatError:
    return CatalogFormatError(
        f"카탈로그 {where}을(를) 읽지 못했습니다. 원인: {cause}. "
        "해결: fixtures/catalog/README.md의 형식과 맞는지 확인해 주세요."
    )
