import hashlib
from collections import Counter

from ebbflow.domain import TransactionRow

_PLACEHOLDERS = {"NONREF", "NOTPROVIDED", "NOT PROVIDED", "-"}


def assign_keys(rows: list[TransactionRow]) -> list[tuple[str, TransactionRow]]:
    seen: Counter[tuple[str, ...]] = Counter()
    ids = Counter((r.bank_id or "").strip() for r in rows)
    out: list[tuple[str, TransactionRow]] = []
    for r in rows:
        bank_id = (r.bank_id or "").strip()
        # Only a reference that is unique in the batch is a key; repeated or placeholder ones are
        # hashed (the hash includes the booking date, so it survives the sync window moving).
        if bank_id and bank_id.upper() not in _PLACEHOLDERS and ids[bank_id] == 1:
            out.append((bank_id, r))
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
