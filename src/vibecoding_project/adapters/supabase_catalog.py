from decimal import Decimal, InvalidOperation

from vibecoding_project.adapters.catalog_json import CatalogFormatError
from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.catalog import Catalog, CompanySettings, Customer, Product
from vibecoding_project.domain.mail_triage import trusted_senders

# 거래처 별칭 표는 ERD에 없다(거래처는 발신 주소로만 식별한다, FR-006). 그래서 aliases는 비어 있다.


def load_catalog_from_db(rest: SupabaseRest) -> Catalog:
    products = rest.select("products", select="*,product_aliases(alias),product_units(unit,factor)", order="id.asc")
    customers = rest.select("customers", select="*,customer_senders(address)", order="id.asc")
    return Catalog(tuple(_product(row) for row in products), tuple(_customer(row) for row in customers))


def load_trusted_senders_from_db(rest: SupabaseRest) -> frozenset[str]:
    """메일 거르기가 믿는 보낸 사람(등록된 거래처 발신 주소)만 읽는다. 상품·단위까지 읽는 load_catalog_from_db보다 가볍다."""
    rows = rest.select("customer_senders", select="address")
    return trusted_senders(Customer(id="", name="", aliases=(), sender_addresses=(row["address"],), currency="") for row in rows)


def add_customer(rest: SupabaseRw, customer: Customer) -> None:
    """거래처 한 줄과 발신 주소를 넣는다(서버 키). 주소는 표에서 유일하다.

    shortcut: 두 줄을 한 거래로 묶지 않아, 주소 넣기가 실패하면 주소 없는 거래처가 남는다. 수신은 한 번에 하나씩 돌아 겹칠 일이 드물다. 겹치면 DB 함수로 묶는다."""
    rest.insert("customers", {"id": customer.id, "name": customer.name, "currency": customer.currency})
    for address in customer.sender_addresses:
        rest.insert("customer_senders", {"customer_id": customer.id, "address": address})


def load_settings_from_db(rest: SupabaseRest) -> CompanySettings:
    rows = rest.select("company_settings", id="eq.1")
    if not rows:
        raise _error("회사 설정", "company_settings에 id=1 행이 없습니다")
    return CompanySettings(tolerance_pct=_decimal(rows[0].get("tolerance_pct"), "허용 오차"))


def _product(row: dict) -> Product:
    where = f"상품 {row['id']}"
    price = _decimal(row.get("contract_price"), f"{where}의 contract_price")
    if price is not None and price <= 0:  # 비어 있는 것은 허용한다(기준 단가가 아직 없는 상품). 값이 있다면 양수여야 한다
        raise _error(where, "contract_price가 0 이하입니다")
    units = {u["unit"]: _decimal(u["factor"], f"{where}의 단위 {u['unit']}") for u in row.get("product_units", [])}
    if units.get(row["base_unit"]) != Decimal(1):
        raise _error(where, f"base_unit '{row['base_unit']}'이 product_units에 없거나 배수가 1이 아닙니다")
    return Product(id=row["id"], name=row["name"], aliases=tuple(a["alias"] for a in row.get("product_aliases", [])),
                   base_unit=row["base_unit"], units=units, contract_price=price, category=row.get("category") or "")


def _customer(row: dict) -> Customer:
    return Customer(id=row["id"], name=row["name"], aliases=(),
                    sender_addresses=tuple(s["address"] for s in row.get("customer_senders", [])),
                    currency=row["currency"], delivery_address=row.get("delivery_address") or "",
                    order_format=row.get("order_format") or "")


def _decimal(value, where: str) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation as error:
        raise _error(where, f"숫자가 아닙니다({value!r})") from error


def _error(where: str, cause: str) -> CatalogFormatError:
    return CatalogFormatError(f"DB의 {where}을(를) 읽지 못했습니다. 원인: {cause}. 해결: supabase/seed/*.sql을 적용했는지, 화면의 회사 설정에서 값을 채웠는지 확인해 주세요.")
