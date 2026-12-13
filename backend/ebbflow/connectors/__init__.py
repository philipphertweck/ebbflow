from ebbflow.config import Settings
from ebbflow.connectors.base import Connector


def available_connectors(settings: Settings) -> dict[str, Connector]:
    # Tasks 6 and 7 register demo (if settings.enable_demo_connector) and dkb here.
    return {}
