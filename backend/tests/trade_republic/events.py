"""Small synthetic Trade Republic events; shapes follow pytr's samples."""

from typing import Any


def event(
    event_id: str = "e1",
    amount: float | None = -4.5,
    event_type: str | None = "CARD_TRANSACTION",
    title: str = "Demo Markt",
    subtitle: str | None = None,
    status: str | None = "EXECUTED",
    timestamp: str = "2026-12-10T10:00:00.000+0000",
    currency: str = "EUR",
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": event_id,
        "timestamp": timestamp,
        "title": title,
        "subtitle": subtitle,
        "icon": "logos/x/v2",
        "avatar": {"asset": "logos/x/v2"},
        "status": status,
        "action": {"type": "timelineDetail", "payload": event_id},
        "amount": None
        if amount is None
        else {"currency": currency, "value": amount, "fractionDigits": 2},
    }
    if event_type is not None:
        item["eventType"] = event_type
    return item


def details(iban: str, reference: str | None = None) -> dict[str, Any]:
    def entry(title: str, text: str) -> dict[str, Any]:
        return {"title": title, "detail": {"text": text, "type": "text"}}

    overview = [entry("Referenz", reference)] if reference else []
    return {
        "sections": [
            {"type": "header", "title": "Du hast etwas gesendet", "data": {"status": "executed"}},
            {"type": "table", "title": "Übersicht", "data": overview},
            {"type": "table", "title": "Empfänger", "data": [entry("IBAN", iban)]},
        ]
    }


def tax_details(
    tax: str | None, section: str = "Übersicht", title: str = "Steuer"
) -> dict[str, Any]:
    """Details of income or a sale; `tax` None leaves the row out."""

    def entry(name: str, text: str) -> dict[str, Any]:
        return {"title": name, "detail": {"text": text, "type": "text"}}

    rows = [entry("Gesamt", "1,00 €")]
    if tax is not None:
        rows.append(entry(title, tax))
    return {"sections": [{"type": "table", "title": section, "data": rows}]}
