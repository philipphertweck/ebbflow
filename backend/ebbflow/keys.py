import hashlib
from collections import Counter
from datetime import date

from ebbflow.domain import TransactionRow

_MAX_KEY = 64
_PLACEHOLDERS = {"NONREF", "NOTPROVIDED", "NOT PROVIDED", "-"}


def assign_keys(rows: list[TransactionRow]) -> list[tuple[str, TransactionRow]]:
    seen: Counter[tuple[str, ...]] = Counter()
    ref_seen: Counter[tuple[str, date]] = Counter()
    out: list[tuple[str, TransactionRow]] = []
    for r in rows:
        bank_id = (r.bank_id or "").strip()
        # Batch-independent: sync windows are whole days, so the ordinal within a (reference, day)
        # group is the same in every window that contains that day. Placeholders are hashed.
        if bank_id and bank_id.upper() not in _PLACEHOLDERS:
            ref = (bank_id, r.booking_date)
            key = f"{bank_id}|{r.booking_date.isoformat()}|{ref_seen[ref]}"
            if len(key) > _MAX_KEY:  # bank data is untrusted; external_key is String(64)
                # "ref\0" keeps this hash space apart from the fallback hash below
                key = hashlib.sha256(b"ref\0" + key.encode()).hexdigest()
            out.append((key, r))
            ref_seen[ref] += 1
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
