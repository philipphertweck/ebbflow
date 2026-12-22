import random
import time
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

from ebbflow.connectors.base import ChallengeHandler, Field, SyncError, SyncSink
from ebbflow.domain import AccountInfo, AccountKind, PositionRow, TransactionRow

_APPROVAL_SECONDS = 3.0
_SHOPS = ["Demo Supermarkt", "Demo Drogerie", "Demo Tankstelle", "Demo Bäckerei", "Demo Kino"]
_SALARY = Decimal("2450.00")
_RENT = Decimal("820.00")
_STREAMING = Decimal("12.99")
# New names go to the end, so that the IBANs of the others stay as they are.
_NAMES = [
    *_SHOPS,
    "Demo Arbeitgeber GmbH",
    "Demo Bank Zinsen",
    "Demo Girokonto",
    "Demo Hausverwaltung",
    "Demo Streaming",
    "Demo Stadtwerke",
    "Demo Welt ETF",
]
_IBAN_INDEX = {n: i + 1 for i, n in enumerate(_NAMES)}

# (external_id, bank_name, kind, has transactions)
_ACCOUNTS = [
    ("demo-giro", "Girokonto", AccountKind.CURRENT, True),
    ("demo-visa", "Visa Kreditkarte", AccountKind.CREDIT_CARD, True),
    ("demo-tagesgeld", "Tagesgeld", AccountKind.INSTANT_SAVINGS, True),
    ("demo-festgeld", "Festgeld 12 Monate", AccountKind.FIXED_TERM, False),
]


# (isin, name, quantity, average price, price); invented, the second one has a loss
_POSITIONS = [
    ("XF0000000001", "Demo Welt ETF", "42.5", "88.20", "104.36"),
    ("XF0000000002", "Demo Solar AG", "30", "41.50", "29.84"),
    ("XF0000000003", "Demo Robotik AG", "8", "132.00", "171.45"),
    ("XF0000000004", "Demo Staatsanleihen ETF", "120.1234", "9.95", "10.12"),
]


def _positions() -> list[PositionRow]:
    return [
        PositionRow(
            isin,
            name,
            Decimal(quantity),
            Decimal(average),
            Decimal(price),
            (Decimal(quantity) * Decimal(price)).quantize(Decimal("0.01")),
        )
        for isin, name, quantity, average, price in _POSITIONS
    ]


def _cents(rng: random.Random, low: int, high: int) -> Decimal:
    return (Decimal(rng.randint(low, high)) / 100).quantize(Decimal("0.01"))


def _demo_tax(net: Decimal) -> Decimal:
    """German flat tax with surcharge (26.375 %) behind a net amount."""
    return (net * Decimal("26.375") / Decimal("73.625")).quantize(Decimal("0.01"))


def _row(
    day: date,
    amount: Decimal,
    name: str,
    purpose: str,
    rng: random.Random,
    tax: Decimal | None = None,
) -> TransactionRow:
    iban = f"DE00{_IBAN_INDEX[name]:018d}"  # DE00 0000 test range, no spaces; fixed per name
    return TransactionRow(
        booking_date=day,
        value_date=day,
        amount=amount,
        currency="EUR",
        counterparty_name=name,
        counterparty_iban=iban,
        purpose=purpose,
        raw={"demo": "1", "amount": str(amount), "day": day.isoformat()},
        tax=tax,
    )


def _day_rows(login: str, ext: str, day: date) -> list[TransactionRow]:
    rng = random.Random(f"{login}|{ext}|{day.isoformat()}")
    rows: list[TransactionRow] = []
    if ext == "demo-giro":
        if day.day == 1:
            rows.append(_row(day, _SALARY, "Demo Arbeitgeber GmbH", "Gehalt", rng))
        for _ in range(rng.randint(0, 3)):
            shop = rng.choice(_SHOPS)
            rows.append(_row(day, -_cents(rng, 150, 9000), shop, f"Einkauf {shop}", rng))
        # After the shops and without their rng, which keeps the other amounts stable.
        if day.day == 3:
            rows.append(_row(day, -_RENT, "Demo Hausverwaltung", "Miete", rng))
        if day.day == 12:
            rows.append(_row(day, -_STREAMING, "Demo Streaming", "Abo", rng))
        if day.day == 18:
            # Even and odd months differ clearly, so that only all bills together look monthly.
            low, high = (8200, 8500) if day.month % 2 == 0 else (5800, 6000)
            power = random.Random(f"{login}|{ext}|{day.isoformat()}|power")
            rows.append(
                _row(day, -_cents(power, low, high), "Demo Stadtwerke", "Stromabschlag", rng)
            )
    elif ext == "demo-visa":
        for _ in range(rng.randint(0, 1)):
            shop = rng.choice(_SHOPS)
            rows.append(_row(day, -_cents(rng, 500, 15000), shop, f"Kartenzahlung {shop}", rng))
    elif ext == "demo-tagesgeld":
        if day.day == 28:
            net = _cents(rng, 100, 1500)
            rows.append(_row(day, net, "Demo Bank Zinsen", "Zinsgutschrift", rng, _demo_tax(net)))
        # Irregular months, so that no contract is detected from them.
        if day.day == 15 and day.month in (3, 5, 10):
            paid = random.Random(f"{login}|{ext}|{day.isoformat()}|dividend")
            net = _cents(paid, 1500, 4000)
            rows.append(_row(day, net, "Demo Welt ETF", "Dividende", rng, _demo_tax(net)))
        if rng.randint(0, 19) == 0:
            sign = rng.choice([-1, 1])
            rows.append(
                _row(day, sign * _cents(rng, 5000, 50000), "Demo Girokonto", "Umbuchung", rng)
            )
    return rows


class DemoConnector:
    id = "demo"
    name = "Demo bank"

    def __init__(
        self,
        now: Callable[[], float] = time.monotonic,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._now = now
        self._today = today
        self.credential_fields = [
            Field("login", "Login", "text", False),
            Field("pin", "PIN", "password", True),
        ]

    def sync(
        self,
        credentials: dict[str, str],
        since_for: Callable[[str], date],
        sink: SyncSink,
        challenge: ChallengeHandler,
    ) -> None:
        if credentials.get("pin") == "0000":
            raise SyncError("Wrong PIN")
        start = self._now()
        challenge.await_approval(
            "Please approve in the demo app", lambda: self._now() - start >= _APPROVAL_SECONDS
        )
        tan = challenge.ask("Enter the TAN shown in the demo app (any 6 digits)")
        if not (len(tan) == 6 and tan.isascii() and tan.isdigit()):
            raise SyncError("Wrong TAN")
        login = credentials.get("login", "")
        today = self._today()
        for ext, bank_name, kind, has_tx in _ACCOUNTS:
            sink.account(AccountInfo(ext, bank_name, kind, "EUR", True, has_tx))
            rng = random.Random(f"{login}|{ext}|balance")
            sink.balance(ext, today, _cents(rng, 100_00, 9000_00))
            if not has_tx:
                continue
            rows: list[TransactionRow] = []
            day = since_for(ext)
            while day <= today:
                rows.extend(_day_rows(login, ext, day))
                day += timedelta(days=1)
            sink.transactions(ext, rows, True)
        sink.account(AccountInfo("demo-depot", "Demo Depot", AccountKind.DEPOT, "EUR", True, False))
        positions = _positions()
        sink.positions("demo-depot", positions)
        total = sum((p.value for p in positions if p.value is not None), Decimal("0.00"))
        sink.balance("demo-depot", today, total)
