from ebbflow.config import Settings
from ebbflow.connectors.base import Connector
from ebbflow.connectors.demo import DemoConnector
from ebbflow.connectors.dkb.connector import DkbConnector
from ebbflow.connectors.trade_republic.connector import TradeRepublicConnector


def available_connectors(settings: Settings) -> dict[str, Connector]:
    dkb = DkbConnector(settings)
    trade_republic = TradeRepublicConnector()
    connectors: dict[str, Connector] = {dkb.id: dkb, trade_republic.id: trade_republic}
    if settings.enable_demo_connector:
        demo = DemoConnector()
        connectors[demo.id] = demo
    return connectors
