"""
Connector Pool – plug-in source registry
==========================================
Each connector implements BaseConnector.  The pool runs them all in
parallel, catches failures per-source, and returns merged results.
"""

from .base import BaseConnector, ConnectorResult, SourceStatus
from .cached_demo import CachedDemoConnector
from .name_search import NameSearchConnector
from .breach import BreachConnector
from .github_connector import GitHubConnector

__all__ = [
    "BaseConnector",
    "ConnectorResult",
    "SourceStatus",
    "CachedDemoConnector",
    "NameSearchConnector",
    "BreachConnector",
    "GitHubConnector",
    "get_all_connectors",
]


def get_all_connectors() -> list[BaseConnector]:
    """Return one instance of every registered connector."""
    return [
        NameSearchConnector(),
        BreachConnector(),
        GitHubConnector(),
        CachedDemoConnector(),
    ]
