"""거래처 식별과 상품 매칭. 정확히 일치할 때만 찾고, 비슷한 것을 자동으로 고르지 않는다(EC-4, EC-5)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from vibecoding_project.domain.catalog import Customer, Product


def normalize_key(text: str) -> str:
    """공백을 하나로 줄이고 대소문자를 없앤다. 그 밖의 변형(부분 일치 등)은 하지 않는다."""
    return " ".join(text.split()).casefold()


@dataclass(frozen=True)
class CustomerMatch:
    status: str  # "matched" | "none" | "ambiguous"
    customer: Customer | None
    candidates: tuple[Customer, ...]


@dataclass(frozen=True)
class ProductMatch:
    status: str  # "matched" | "none" | "ambiguous"
    product: Product | None
    candidates: tuple[Product, ...]


def identify_customer(sender_address: str, customers: Sequence[Customer]) -> CustomerMatch:
    key = normalize_key(sender_address)
    found = tuple(
        customer
        for customer in customers
        if key and key in {normalize_key(address) for address in customer.sender_addresses}
    )
    return CustomerMatch(*_verdict(found))


def match_product(
    raw_name: str,
    products: Sequence[Product],
    learned_aliases: Mapping[str, str] | None = None,
) -> ProductMatch:
    """원문 품명이 상품 코드·이름·별칭, 또는 담당자가 확정한 별칭과 정확히 같으면 매칭한다.

    같은 이름이 상품 둘 이상에 걸리면 고르지 않고 ambiguous로 돌려 담당자가 고르게 한다."""
    key = normalize_key(raw_name)
    learned = learned_aliases or {}
    found = tuple(
        product
        for product in products
        if key and (key in _keys_of(product) or learned.get(key) == product.id)
    )
    return ProductMatch(*_verdict(found))


def confirm_alias(raw_name: str, product_id: str, learned_aliases: Mapping[str, str]) -> dict[str, str]:
    """담당자가 확정한 매칭을 별칭으로 더한 새 사전을 돌려준다(받은 사전은 바꾸지 않는다)."""
    return {**learned_aliases, normalize_key(raw_name): product_id}


def _keys_of(product: Product) -> set[str]:
    return {normalize_key(name) for name in (product.id, product.name, *product.aliases)}


def _verdict(found: tuple):
    if not found:
        return "none", None, ()
    if len(found) == 1:
        return "matched", found[0], found
    return "ambiguous", None, found
