"""
Point d'entrée principal de l'agent Error Sentinel.

ARCHITECTURE DE L'AGENT:
┌─────────────────────────────────────────────────────────────────┐
│                      Error Sentinel Agent                        │
├─────────────────────────────────────────────────────────────────┤
│  1. INGESTION     → Récupère les erreurs brutes (Sentry/Azure)  │
│  2. CLUSTERING    → Regroupe par cause racine (embeddings)      │
│  3. CONTEXT       → Enrichit via Airweave (code, tickets, docs) │
│  4. SEVERITY      → Détermine la sévérité (S1-S4)               │
│  5. ALERTING      → Envoie l'alerte Slack enrichie              │
└─────────────────────────────────────────────────────────────────┘

POURQUOI cette architecture en pipeline ?
- Chaque étape est indépendante et testable
- Facilite le debug (on peut inspecter l'état entre chaque étape)
- Permet d'ajouter des étapes sans modifier le reste
"""

import asyncio
import sys

import structlog

from src.config import get_settings

# Configuration du logger structuré
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        # En dev: logs colorés. En prod: JSON pour les outils de monitoring
        structlog.dev.ConsoleRenderer() if get_settings().debug else structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


async def run_scan_cycle() -> None:
    """
    Exécute un cycle complet de scan des erreurs.

    C'est la fonction principale qui orchestre le pipeline:
    Ingestion → Clustering → Context → Severity → Alerting
    """
    settings = get_settings()
    logger.info(
        "scan_cycle_started",
        environment=settings.environment,
        scan_interval=settings.scan_interval_minutes,
    )

    try:
        # === Phase 1: Ingestion ===
        # TODO (Phase 1.2): Implémenter la récupération des erreurs
        raw_errors = []  # Placeholder
        logger.info("ingestion_complete", error_count=len(raw_errors))

        # === Phase 2: Clustering Sémantique ===
        # TODO (Phase 2.1): Implémenter le clustering
        clustered_errors = []  # Placeholder
        logger.info("clustering_complete", cluster_count=len(clustered_errors))

        # === Phase 3: Récupération de Contexte (Airweave) ===
        # TODO (Phase 2.2): Implémenter l'enrichissement via Airweave
        enriched_errors = []  # Placeholder
        logger.info("context_enrichment_complete")

        # === Phase 4: Détermination de la Sévérité ===
        # TODO (Phase 3.1): Implémenter la logique de sévérité
        logger.info("severity_determination_complete")

        # === Phase 5: Alerting ===
        # TODO (Phase 3.2): Implémenter l'envoi des alertes Slack
        logger.info("alerting_complete", alerts_sent=0)

        logger.info("scan_cycle_complete")

    except Exception as e:
        logger.exception("scan_cycle_failed", error=str(e))
        raise


async def main_async() -> None:
    """Point d'entrée async de l'application."""
    settings = get_settings()

    logger.info(
        "agent_starting",
        app_name=settings.app_name,
        version="0.1.0",
        environment=settings.environment,
    )

    # Pour l'instant, exécute un seul cycle (le scheduler gérera la récurrence)
    await run_scan_cycle()

    logger.info("agent_finished")


def main() -> None:
    """Point d'entrée CLI de l'application.

    POURQUOI asyncio ?
    - Les appels API (Sentry, Airweave, Slack) sont I/O-bound
    - async/await permet de paralléliser ces appels
    - Meilleure performance que des appels synchrones séquentiels
    """
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        logger.info("agent_interrupted")
        sys.exit(0)
    except Exception as e:
        logger.exception("agent_crashed", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
