"""
Module de récupération de contexte via Airweave.

Ce module enrichit les erreurs avec du contexte provenant de:
- GitHub (code source, commits, PRs)
- Linear (tickets, issues)
- Slack (discussions passées)
"""

from src.context.airweave_client import (
    AirweaveClient,
    ContextResult,
    enrich_cluster,
    enrich_clusters,
)
from src.context.models import CodeContext, EnrichedContext, SlackContext, TicketContext

__all__ = [
    "AirweaveClient",
    "ContextResult",
    "enrich_cluster",
    "enrich_clusters",
    "EnrichedContext",
    "CodeContext",
    "TicketContext",
    "SlackContext",
]
