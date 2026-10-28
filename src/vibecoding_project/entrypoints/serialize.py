from vibecoding_project.domain.workflow import WorkflowResult


def _text(value) -> str | None:
    return None if value is None else str(value)


def _line(line, product, check) -> dict:
    return {
        "product_name": line.product_name, "quantity": _text(line.quantity), "unit": line.unit,
        "unit_price": _text(line.unit_price), "price_currency": line.price_currency,
        "ambiguous_fields": list(line.ambiguous_fields),
        "product": None if product is None else {"id": product.id, "name": product.name},
        "check": {
            "ok": check.ok, "base_quantity": _text(check.base_quantity),
            "unit_price_per_base_krw": _text(check.unit_price_per_base_krw), "deviation_pct": _text(check.deviation_pct),
            "fx_as_of": _text(check.fx_as_of),
            "issues": [{"code": i.code.value, "message": i.message, "evidence": dict(i.evidence)} for i in check.issues],
        },
    }


def request_to_dict(request) -> dict:
    return {
        "request_id": request.request_id, "message_id": request.message_id, "sender_address": request.sender_address,
        "subject": request.subject, "accepted_at": request.accepted_at.isoformat(),
        "status": request.status.value, "status_label": request.status.label,
        "ai_stage": request.ai_stage.value, "ai_stage_label": request.ai_stage.label, "order_number": request.order_number,
    }


def order_to_screen_dict(order) -> dict:
    version = order.current_version
    header = version.header
    return {
        "order_id": order.order_id, "order_number": order.order_number, "version": version.version,
        "header": {"po_number": header.po_number, "ship_to": header.ship_to, "desired_date": _text(header.desired_date),
                   "currency": header.currency},
        "items": [{"product_id": i.product_id, "quantity": str(i.quantity), "unit": i.unit, "base_quantity": str(i.base_quantity),
                   "unit_price": _text(i.unit_price), "unit_price_krw": _text(i.unit_price_krw), "fx_rate": _text(i.fx_rate),
                   "fx_as_of": _text(i.fx_as_of), "checks": dict(i.checks)} for i in version.items],
    }


def workflow_result_to_dict(result: WorkflowResult) -> dict:
    """확인 화면이 읽을 JSON. 숫자와 날짜는 문자열로 보낸다(소수 정밀도 보존)."""
    request, order, customer, judgement, draft = result.request, result.normalized, result.customer, result.judgement, result.draft
    return {
        "request": request_to_dict(request),
        "duplicate": result.duplicate, "notice": result.notice,
        "customer": None if customer is None else {
            "status": customer.status, "id": customer.customer and customer.customer.id,
            "name": customer.customer and customer.customer.name},
        "order": None if order is None else {
            "header": {"po_number": order.po_number, "ship_to": order.ship_to, "desired_date": _text(order.desired_date),
                       "currency": order.currency, "ambiguous_fields": list(order.header_ambiguous_fields)},
            "lines": [_line(l, p, c) for l, p, c in zip(order.lines, result.products, result.checks)]},
        "judgement": None if judgement is None else {
            "verdict": judgement.verdict.value, "target_request_id": judgement.target_request_id, "via": judgement.via,
            "reasons": list(judgement.reasons), "comparable": judgement.comparable, "similarity": _text(judgement.similarity),
            "changes": [{"scope": c.scope, "kind": c.kind, "key": c.key, "label": c.label, "field": c.field,
                         "before": c.before, "after": c.after} for c in judgement.changes]},
        "draft": None if draft is None else {
            "outbound_id": draft.outbound_id, "status": draft.status.value, "subject": draft.subject},
        "attachments": [{"filename": a.filename, "readable": a.readable, "error": a.error} for a in result.attachments],
    }
