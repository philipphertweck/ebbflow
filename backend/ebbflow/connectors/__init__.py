from ebbflow.config import Settings
from ebbflow.connectors.base import Connector
from ebbflow.connectors.demo import DemoConnector


def available_connectors(settings: Settings) -> dict[str, Connector]:
    # Task 7 registers dkb here.
    connectors: dict[str, Connector] = {}
    if settings.enable_demo_connector:
        demo = DemoConnector()
        connectors[demo.id] = demo
    return connectors
