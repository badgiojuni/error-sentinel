"""
Module d'ingestion des logs depuis les sources externes.

Ce module fournit des clients pour récupérer les erreurs depuis
différentes sources (Sentry, Azure Log Analytics, etc.) et les
convertir en un format normalisé (RawError).
"""

from src.ingestion.models import ErrorLevel, ErrorStatus, RawError, SentryIssue
from src.ingestion.sentry_client import SentryAPIError, SentryClient, fetch_recent_errors

__all__ = [
    # Modèles
    "RawError",
    "SentryIssue",
    "ErrorLevel",
    "ErrorStatus",
    # Client Sentry
    "SentryClient",
    "SentryAPIError",
    "fetch_recent_errors",
]
