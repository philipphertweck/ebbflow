from ebbflow.config import Settings
from ebbflow.connectors.base import Connector
from ebbflow.connectors.demo import DemoConnector
from ebbflow.connectors.dkb.connector import DkbConnector


def available_connectors(settings: Settings) -> dict[str, Connector]:
    dkb = DkbConnector(settings)
    connectors: dict[str, Connector] = {dkb.id: dkb}
    if settings.enable_demo_connector:
        demo = DemoConnector()
        connectors[demo.id] = demo
    return connectors
