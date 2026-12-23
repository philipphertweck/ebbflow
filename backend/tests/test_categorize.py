import time
from decimal import Decimal

import pytest

from ebbflow.categorize import Rules, counterparty_key, learnable, match, normalize, prepare
from ebbflow.default_rules import DEFAULT_RULES

# key -> (id, kind)
CATEGORIES = {
    "groceries": (1, "expense"),
    "household": (2, "expense"),
    "housing": (3, "expense"),
    "dining": (4, "expense"),
    "shopping": (5, "expense"),
    "salary": (6, "income"),
    "transfer": (7, "transfer"),
    "entertainment": (8, "expense"),
}
OWN_IBAN = "DE00000000000000000042"


def rules(
    counterparty: dict[str, int] | None = None,
    text: dict[str, int] | None = None,
    ibans: tuple[str, ...] = (),
) -> Rules:
    return prepare(counterparty or {}, text or {}, ibans, CATEGORIES)


def run(
    r: Rules,
    name: str | None = None,
    purpose: str | None = None,
    amount: str = "-1.00",
    iban: str | None = None,
) -> tuple[int | None, str | None]:
    return match(r, Decimal(amount), name, iban, purpose)


def test_normalize() -> None:
    assert normalize("  Bäckerei Müller-Groß, ÖL & Über! ") == ("baeckerei mueller gross oel ueber")
    assert normalize("a_b.c") == "a b c"
    assert normalize("BA\u0308CKER") == "baecker"  # decomposed umlaut
    assert normalize("!?") == ""


@pytest.mark.parametrize(
    "name,key",
    [
        ("REWE Markt 1234", "rewe markt"),
        ("Aral Station AB12 Berlin", "aral station berlin"),
        ("4711", "4711"),
        ("o2", "o2"),
        ("--", None),
        ("", None),
        (None, None),
    ],
)
def test_counterparty_key(name: str | None, key: str | None) -> None:
    assert counterparty_key(name) == key


@pytest.mark.parametrize(
    "name,expected",
    [
        ("Vermieter Schmidt", True),
        ("PayPal Europe S.a.r.l.", False),
        ("KLARNA BANK AB", False),
        ("SumUp *Kiosk", False),
        (None, False),
        ("...", False),
    ],
)
def test_learnable(name: str | None, expected: bool) -> None:
    assert learnable(name) is expected


def test_step_order() -> None:
    r = rules({"rewe": 4}, {"party": 8}, (OWN_IBAN,))
    args = {"name": "REWE 55", "purpose": "party", "iban": OWN_IBAN}
    assert run(r, **args) == (4, "rule")  # learned before text
    r = rules(text={"party": 8}, ibans=(OWN_IBAN,))
    assert run(r, **args) == (8, "rule")  # text before own account
    r = rules(ibans=(OWN_IBAN,))
    assert run(r, **args) == (7, "default")  # own account before default
    assert run(rules(), **args) == (1, "default")
    assert run(rules(), name="nobody", purpose="nothing") == (None, None)


def test_patterns_match_whole_words_only() -> None:
    assert run(rules(), name="Admin Service") == (None, None)
    assert run(rules(), name="DM-Drogerie Markt") == (2, "default")
    assert run(rules(text={"pizza": 4}), purpose="pizzaria") == (None, None)


def test_umlauts_match_either_spelling() -> None:
    assert run(rules(), name="Bäckerei Schmidt") == (1, "default")
    assert run(rules(), name="BAECKEREI SCHMIDT") == (1, "default")


def test_longest_pattern_wins() -> None:
    assert run(rules(text={"markt": 4, "super markt": 5}), name="Super Markt") == (5, "rule")
    assert run(rules(), name="Amazon Prime") == (8, "default")
    assert run(rules(), name="Amazon EU") == (5, "default")


def test_text_rule_does_not_span_name_and_purpose() -> None:
    assert run(rules(text={"foo bar": 4}), name="foo", purpose="bar") == (None, None)


def test_counterparty_before_purpose_for_default_rules() -> None:
    assert run(rules(), name="REWE", purpose="netflix gutschein") == (1, "default")
    assert run(rules(), name="PayPal", purpose="Ihr Einkauf bei Netflix") == (8, "default")


def test_income_rules_need_a_positive_amount() -> None:
    assert run(rules(), purpose="Gehalt", amount="2000.00") == (6, "default")
    assert run(rules(), purpose="Gehalt", amount="-2000.00") == (None, None)
    assert run(rules(), purpose="Gehalt", amount="0.00") == (None, None)


def test_refund_stays_in_the_expense_category() -> None:
    assert run(rules(), name="REWE", amount="12.00") == (1, "default")


def test_own_iban_tolerates_spaces_and_case() -> None:
    r = rules(ibans=("de00 0000 0000 0000 0000 42",))
    assert run(r, iban="DE00 000000000000000042") == (7, "default")
    assert run(r, iban=OWN_IBAN.lower()) == (7, "default")
    assert run(r, iban="DE00000000000000000043") == (None, None)


def test_default_patterns_are_normalized_unique_and_seeded(db_categories: set[str]) -> None:
    patterns = [p for patterns in DEFAULT_RULES.values() for p in patterns]
    assert [p for p in patterns if p != normalize(p) or not p] == []
    assert sorted({p for p in patterns if patterns.count(p) > 1}) == []
    assert set(DEFAULT_RULES) <= db_categories
    assert 200 <= len(patterns) <= 500


@pytest.mark.parametrize(
    "name,purpose,amount,key",
    [
        ("Demo Supermarkt", "Einkauf Demo Supermarkt", "-5.00", "groceries"),
        ("Demo Drogerie", "Kartenzahlung Demo Drogerie", "-5.00", "household"),
        ("Demo Tankstelle", None, "-5.00", "mobility"),
        ("Demo Bäckerei", None, "-5.00", "groceries"),
        ("Demo Kino", None, "-5.00", "entertainment"),
        ("Demo Arbeitgeber GmbH", "Gehalt", "2450.00", "salary"),
        ("Demo Bank Zinsen", "Zinsgutschrift", "3.00", "capital_income"),
        ("Demo Girokonto", "Umbuchung", "-100.00", "transfer"),
    ],
)
def test_demo_bank_rows_are_categorized(
    name: str, purpose: str | None, amount: str, key: str
) -> None:
    income = ("salary", "capital_income")
    ids = {k: (i, "income" if k in income else "expense") for i, k in enumerate(DEFAULT_RULES)}
    assert run(prepare({}, {}, (), ids), name, purpose, amount) == (ids[key][0], "default")


def test_ten_thousand_rows_are_fast() -> None:
    ids = {k: (i, "expense") for i, k in enumerate(DEFAULT_RULES)}
    r = prepare({}, {}, (), ids)
    start = time.perf_counter()
    for i in range(10_000):
        run(r, f"Unbekannte Firma {i} GmbH", "Rechnung 2026 vielen Dank fuer Ihren Auftrag " * 3)
    assert time.perf_counter() - start < 2


def test_hint_comes_after_own_ibans_and_before_default_rules() -> None:
    ids = {"savings": (1, "transfer"), "transfer": (2, "transfer"), "shopping": (3, "expense")}
    rules = prepare({}, {}, ["DE00 1"], ids)
    minus = Decimal(-1)
    assert match(rules, minus, "Amazon", None, None, "savings") == (1, "default")
    assert match(rules, minus, "Amazon", "DE001", None, "savings") == (2, "default")
    assert match(rules, minus, "Amazon", None, None, "no_such_key") == (3, "default")
