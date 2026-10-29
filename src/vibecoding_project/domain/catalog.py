from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Product:
    """회사 설정의 상품. units는 '기본 단위 1에 대한 배수'(예: 양파 박스 = 20kg이면 {"박스": 20})."""

    id: str
    name: str
    aliases: tuple[str, ...]
    base_unit: str
    units: dict[str, Decimal]
    contract_price: Decimal | None  # 기본 단위당 원. 없으면(None) 단가를 비교하지 못하고 그 사실을 문제로 알린다
    category: str = ""


@dataclass(frozen=True)
class Customer:
    id: str
    name: str
    aliases: tuple[str, ...]
    sender_addresses: tuple[str, ...]
    currency: str
    delivery_address: str = ""
    order_format: str = ""


@dataclass(frozen=True)
class CompanySettings:
    """회사 설정(F10) 중 검증에 쓰는 값. 값은 코드에 고정하지 않고 밖에서 넣는다.

    tolerance_pct가 None이면(DB에서 아직 입력하지 않음) 단가를 비교하지 못하고 그 사실을 문제로 알린다.
    max_base_quantity는 spec에 기준값이 없어 설정했을 때만 '상식 밖 수량'을 검사한다."""

    tolerance_pct: Decimal | None
    max_base_quantity: Decimal | None = None


@dataclass(frozen=True)
class Catalog:
    products: tuple[Product, ...]
    customers: tuple[Customer, ...]
