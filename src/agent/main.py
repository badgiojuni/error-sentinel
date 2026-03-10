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
from datetime import datetime, timezone

import structlog

from src.clustering import ErrorCluster, cluster_errors
from src.config import get_settings
from src.context import ContextResult, enrich_clusters
from src.ingestion import RawError, SentryAPIError, SentryClient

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


# === État de l'agent (en mémoire) ===
# CONCEPT: On garde trace des erreurs déjà traitées pour éviter les doublons
# En production, on utiliserait Redis ou une base de données
_processed_error_ids: set[str] = set()
_last_scan_time: datetime | None = None


def _filter_new_errors(errors: list[RawError]) -> list[RawError]:
    """
    Filtre les erreurs déjà traitées lors des scans précédents.

    POURQUOI filtrer ?
    - Évite d'alerter plusieurs fois pour la même erreur
    - Réduit le bruit dans les notifications
    - Permet de détecter uniquement les NOUVELLES erreurs

    CONCEPT: Idempotence
    Un système idempotent produit le même résultat même si on l'exécute
    plusieurs fois. Ici, on ne traite une erreur qu'une seule fois.
    """
    global _processed_error_ids

    new_errors = []
    for error in errors:
        if error.id not in _processed_error_ids:
            new_errors.append(error)
            _processed_error_ids.add(error.id)

    # Limite la taille du cache (évite les fuites mémoire)
    # Garde seulement les 10000 derniers IDs
    if len(_processed_error_ids) > 10000:
        # Convertit en liste, garde les 5000 derniers, reconvertit en set
        _processed_error_ids = set(list(_processed_error_ids)[-5000:])
        logger.debug("processed_ids_cache_trimmed", new_size=len(_processed_error_ids))

    return new_errors


async def ingest_errors() -> list[RawError]:
    """
    Phase 1: Ingestion des erreurs depuis Sentry.

    Returns:
        Liste des nouvelles erreurs (non encore traitées)
    """
    settings = get_settings()

    # Vérifie que Sentry est configuré
    if not settings.sentry_auth_token:
        logger.warning("sentry_not_configured", message="SENTRY_AUTH_TOKEN manquant, skip ingestion")
        return []

    try:
        async with SentryClient() as client:
            # Récupère les erreurs des dernières heures
            # (basé sur l'intervalle de scan pour ne pas rater d'erreurs)
            hours_to_fetch = max(1, settings.scan_interval_minutes * 2 // 60 + 1)
            raw_errors = await client.get_recent_issues(
                hours=hours_to_fetch,
                limit=100,
                status="unresolved",
            )

            # Filtre les erreurs déjà traitées
            new_errors = _filter_new_errors(raw_errors)

            logger.info(
                "ingestion_complete",
                total_fetched=len(raw_errors),
                new_errors=len(new_errors),
                already_processed=len(raw_errors) - len(new_errors),
            )

            return new_errors

    except SentryAPIError as e:
        logger.error("sentry_api_error", status_code=e.status_code, message=e.message)
        return []
    except ValueError as e:
        logger.error("sentry_config_error", error=str(e))
        return []


async def run_scan_cycle() -> dict:
    """
    Exécute un cycle complet de scan des erreurs.

    C'est la fonction principale qui orchestre le pipeline:
    Ingestion → Clustering → Context → Severity → Alerting

    Returns:
        Statistiques du cycle (pour monitoring/debug)
    """
    global _last_scan_time

    settings = get_settings()
    cycle_start = datetime.now(tz=timezone.utc)

    logger.info(
        "scan_cycle_started",
        environment=settings.environment,
        scan_interval=settings.scan_interval_minutes,
        last_scan=_last_scan_time.isoformat() if _last_scan_time else "never",
    )

    stats = {
        "cycle_start": cycle_start.isoformat(),
        "errors_ingested": 0,
        "errors_clustered": 0,
        "alerts_sent": 0,
        "duration_seconds": 0,
    }

    try:
        # === Phase 1: Ingestion ===
        raw_errors = await ingest_errors()
        stats["errors_ingested"] = len(raw_errors)

        if not raw_errors:
            logger.info("no_new_errors", message="Aucune nouvelle erreur à traiter")
        else:
            # Affiche un résumé des erreurs trouvées
            for error in raw_errors[:5]:  # Limite à 5 pour le log
                logger.info(
                    "new_error_detected",
                    short_id=error.short_id,
                    title=error.title[:80],
                    count=error.count,
                    level=error.level.value,
                )

            if len(raw_errors) > 5:
                logger.info("more_errors", additional_count=len(raw_errors) - 5)

        # === Phase 2: Clustering Sémantique ===
        # Regroupe les erreurs similaires par cause racine
        if raw_errors:
            clusters = cluster_errors(raw_errors, similarity_threshold=0.70)
            stats["errors_clustered"] = len(clusters)

            # Log les clusters trouvés
            for cluster in clusters[:5]:  # Limite à 5 pour le log
                logger.info(
                    "error_cluster",
                    cluster_id=cluster.id,
                    size=cluster.size,
                    total_count=cluster.total_count,
                    title=cluster.title[:60],
                )

            if len(clusters) > 5:
                logger.info("more_clusters", additional_count=len(clusters) - 5)
        else:
            clusters = []
            stats["errors_clustered"] = 0

        logger.info(
            "clustering_complete",
            input_errors=len(raw_errors),
            output_clusters=len(clusters),
        )

        # === Phase 3: Récupération de Contexte (Airweave) ===
        # Enrichit chaque cluster avec du contexte (code, tickets, discussions)
        if clusters:
            enriched_results = await enrich_clusters(clusters)

            # Log le contexte trouvé
            for result in enriched_results:
                if result.context.has_context:
                    logger.info(
                        "context_found",
                        cluster_id=result.cluster.id,
                        title=result.cluster.title[:50],
                        context_summary=result.context.summary,
                    )
        else:
            enriched_results = []

        logger.info(
            "context_enrichment_complete",
            clusters_enriched=len(enriched_results),
            with_context=sum(1 for r in enriched_results if r.context.has_context),
        )

        # === Phase 4: Détermination de la Sévérité ===
        # TODO (Phase 3.1): Implémenter la logique de sévérité
        logger.info("severity_determination_complete")

        # === Phase 5: Alerting ===
        # TODO (Phase 3.2): Implémenter l'envoi des alertes Slack
        stats["alerts_sent"] = 0
        logger.info("alerting_complete", alerts_sent=stats["alerts_sent"])

        # Mise à jour du timestamp
        _last_scan_time = cycle_start

        # Calcul de la durée
        cycle_end = datetime.now(tz=timezone.utc)
        stats["duration_seconds"] = (cycle_end - cycle_start).total_seconds()

        logger.info(
            "scan_cycle_complete",
            duration_seconds=stats["duration_seconds"],
            errors_processed=stats["errors_ingested"],
        )

        return stats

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

    # Exécute un seul cycle (le scheduler gérera la récurrence)
    stats = await run_scan_cycle()

    logger.info("agent_finished", stats=stats)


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
