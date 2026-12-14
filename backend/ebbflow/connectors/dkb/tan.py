from collections.abc import Mapping
from typing import Any

from ebbflow.connectors.base import SyncError

_APP = "940"  # DKB app approval


def choose_tan_mechanism(mechanisms: Mapping[str, Any]) -> str:
    # Decoupled = the bank announces a max poll count (TwoStepParameters7.decoupled_max_poll_number).
    decoupled = [
        sf
        for sf, p in mechanisms.items()
        if getattr(p, "decoupled_max_poll_number", None) is not None
    ]
    if _APP in decoupled:
        return _APP
    if len(decoupled) == 1:
        return decoupled[0]
    offered = ", ".join(f"{sf} {getattr(p, 'name', '')}".strip() for sf, p in mechanisms.items())
    raise SyncError(f"DKB offers no app approval method; offered: {offered}")
