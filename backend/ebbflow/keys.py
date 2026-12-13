import hashlib
from collections import Counter

from ebbflow.domain import TransactionRow


def assign_keys(rows: list[TransactionRow]) -> list[tuple[str, TransactionRow]]:
    seen: Counter[tuple[str, ...]] = Counter()
    out: list[tuple[str, TransactionRow]] = []
    for r in rows:
        if r.bank_id:
            out.append((r.bank_id, r))
            continue
        parts = (
            r.booking_date.isoformat(),
            f"{r.amount:.2f}",
            r.counterparty_name or "",
            r.counterparty_iban or "",
            r.purpose or "",
        )
        n = seen[parts]
        seen[parts] += 1
        out.append((hashlib.sha256("|".join((*parts, str(n))).encode()).hexdigest(), r))
    return out
