import requests
from config.config import Config
from config.logger import get_logger
from flask import current_app

logger = get_logger(__name__)

def is_super_node() -> bool:
    return Config.PEER_ROLE.lower() == "super_peer"


def get_statistics():
    if is_super_node():
        super_node = getattr(current_app, "super_node", None)
        if not super_node or not hasattr(super_node, "aggregation_storage"):
            logger.error("SuperNode or aggregation_storage not found.")
            return {"error": "SuperNode not available"}, 500

        agg = super_node.aggregation_storage
        all_stats = agg.get_global_stats()
        return {"all": all_stats}
