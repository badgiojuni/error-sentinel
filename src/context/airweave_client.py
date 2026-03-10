"""
Client pour interagir avec Airweave.

CONCEPT CLÉ: RAG (Retrieval-Augmented Generation)

RAG consiste à:
1. RETRIEVAL: Récupérer des documents pertinents (via Airweave)
2. AUGMENTATION: Enrichir le contexte avec ces documents
3. (GENERATION): Optionnellement, générer une réponse avec un LLM

Ici, on fait surtout du Retrieval et de l'Augmentation.
La génération sera dans la phase d'alerting (message Slack).

POURQUOI Airweave plutôt que des APIs directes ?
- Interface unifiée pour toutes les sources
- Recherche sémantique (pas juste des mots-clés)
- Synchronisation automatique des données
- Moins de code à maintenir
"""

import time
from dataclasses import dataclass

import structlog

from src.clustering import ErrorCluster
from src.config import get_settings
from src.context.models import (
    CodeContext,
    EnrichedContext,
    SlackContext,
    TicketContext,
)

logger = structlog.get_logger(__name__)


@dataclass
class ContextResult:
    """Résultat de l'enrichissement d'un cluster."""

    cluster: ErrorCluster
    context: EnrichedContext


class AirweaveClient:
    """
    Client pour la recherche de contexte via Airweave.

    Usage:
        async with AirweaveClient() as client:
            context = await client.search("TypeError in UserProfile.js")

    NOTE: Si Airweave n'est pas configuré, le client fonctionne en mode
    "passthrough" et retourne un contexte vide. Cela permet de développer
    et tester sans avoir Airweave running.
    """

    def __init__(
        self,
        api_url: str | None = None,
        api_key: str | None = None,
        collection_id: str | None = None,
    ):
        """
        Initialise le client Airweave.

        Args:
            api_url: URL de l'API Airweave (défaut: depuis .env)
            api_key: Clé API Airweave (défaut: depuis .env)
            collection_id: ID de la collection à rechercher
        """
        settings = get_settings()

        self.api_url = api_url or settings.airweave_api_url
        self.api_key = api_key or (
            settings.airweave_api_key.get_secret_value()
            if settings.airweave_api_key
            else None
        )
        self.collection_id = collection_id or "default"

        # Client SDK (initialisé dans __aenter__)
        self._sdk = None
        self._enabled = bool(self.api_key)

        if not self._enabled:
            logger.warning(
                "airweave_not_configured",
                message="AIRWEAVE_API_KEY manquant, mode passthrough activé"
            )

    async def __aenter__(self) -> "AirweaveClient":
        """Initialise le client SDK."""
        if self._enabled:
            try:
                from airweave import AsyncAirweaveSDK

                self._sdk = AsyncAirweaveSDK(
                    api_key=self.api_key,
                    base_url=self.api_url,
                )
                logger.debug("airweave_client_connected", url=self.api_url)
            except Exception as e:
                logger.warning("airweave_connection_failed", error=str(e))
                self._enabled = False

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Ferme le client."""
        # Le SDK Airweave ne nécessite pas de fermeture explicite
        logger.debug("airweave_client_disconnected")

    async def search(
        self,
        query: str,
        limit: int = 10,
        sources: list[str] | None = None,
    ) -> EnrichedContext:
        """
        Recherche du contexte pertinent pour une requête.

        Args:
            query: La requête de recherche (ex: "TypeError in UserProfile.js")
            limit: Nombre maximum de résultats par type
            sources: Filtrer par sources (ex: ["github", "slack", "linear"])

        Returns:
            EnrichedContext avec les résultats trouvés
        """
        start_time = time.time()

        if not self._enabled or not self._sdk:
            # Mode passthrough: retourne un contexte vide
            return EnrichedContext(
                query_used=query,
                search_duration_ms=0,
                total_results=0,
            )

        logger.info("airweave_search_started", query=query[:100], limit=limit)

        try:
            from airweave import SearchRequest

            # Effectue la recherche
            response = await self._sdk.collections.search(
                readable_id=self.collection_id,
                request=SearchRequest(
                    query=query,
                    limit=limit,
                    rerank=True,  # Améliore la pertinence des résultats
                ),
            )

            # Parse les résultats
            context = self._parse_search_results(query, response)

            duration_ms = (time.time() - start_time) * 1000
            context.search_duration_ms = duration_ms

            logger.info(
                "airweave_search_complete",
                query=query[:50],
                total_results=context.total_results,
                duration_ms=round(duration_ms, 2),
                summary=context.summary,
            )

            return context

        except Exception as e:
            logger.error("airweave_search_failed", error=str(e), query=query[:50])
            return EnrichedContext(
                query_used=query,
                search_duration_ms=(time.time() - start_time) * 1000,
                total_results=0,
            )

    def _parse_search_results(self, query: str, response) -> EnrichedContext:
        """
        Parse les résultats de recherche Airweave.

        Airweave retourne des résultats de différents types (code, tickets, etc.)
        qu'on doit classifier et convertir en nos modèles.
        """
        code_contexts = []
        ticket_contexts = []
        slack_contexts = []

        # Les résultats sont dans response.results
        results = getattr(response, "results", []) or []

        for result in results:
            # Détermine le type de résultat basé sur la source
            source_type = self._get_source_type(result)
            score = getattr(result, "score", 0.0) or 0.0

            if source_type == "code":
                code_contexts.append(self._parse_code_result(result, score))
            elif source_type == "ticket":
                ticket_contexts.append(self._parse_ticket_result(result, score))
            elif source_type == "slack":
                slack_contexts.append(self._parse_slack_result(result, score))

        return EnrichedContext(
            query_used=query,
            code_contexts=code_contexts,
            ticket_contexts=ticket_contexts,
            slack_contexts=slack_contexts,
            total_results=len(results),
        )

    def _get_source_type(self, result) -> str:
        """Détermine le type de source d'un résultat."""
        # Le type peut être dans metadata.source ou entity_type
        metadata = getattr(result, "metadata", {}) or {}
        entity_type = getattr(result, "entity_type", "") or ""

        source = metadata.get("source", "").lower()

        if any(x in source or x in entity_type.lower() for x in ["github", "gitlab", "code", "file"]):
            return "code"
        elif any(x in source or x in entity_type.lower() for x in ["linear", "jira", "ticket", "issue"]):
            return "ticket"
        elif any(x in source or x in entity_type.lower() for x in ["slack", "message", "channel"]):
            return "slack"

        return "unknown"

    def _parse_code_result(self, result, score: float) -> CodeContext:
        """Parse un résultat de type code."""
        metadata = getattr(result, "metadata", {}) or {}
        content = getattr(result, "content", "") or ""

        return CodeContext(
            source=metadata.get("source", "github"),
            file_path=metadata.get("file_path", metadata.get("path", "unknown")),
            line_number=metadata.get("line_number"),
            code_snippet=content[:500] if content else None,
            last_commit_sha=metadata.get("commit_sha"),
            last_commit_message=metadata.get("commit_message"),
            last_commit_author=metadata.get("author"),
            url=metadata.get("url"),
            relevance_score=score,
        )

    def _parse_ticket_result(self, result, score: float) -> TicketContext:
        """Parse un résultat de type ticket."""
        metadata = getattr(result, "metadata", {}) or {}
        content = getattr(result, "content", "") or ""

        return TicketContext(
            source=metadata.get("source", "linear"),
            ticket_id=metadata.get("ticket_id", metadata.get("id", "unknown")),
            title=metadata.get("title", content[:100] if content else "No title"),
            status=metadata.get("status", "unknown"),
            priority=metadata.get("priority"),
            assignee=metadata.get("assignee"),
            description=content[:500] if content else None,
            url=metadata.get("url"),
            relevance_score=score,
        )

    def _parse_slack_result(self, result, score: float) -> SlackContext:
        """Parse un résultat de type Slack."""
        metadata = getattr(result, "metadata", {}) or {}
        content = getattr(result, "content", "") or ""

        from datetime import datetime, timezone

        return SlackContext(
            channel=metadata.get("channel", "#unknown"),
            author=metadata.get("author", metadata.get("user", "unknown")),
            message=content[:500] if content else "",
            timestamp=datetime.now(tz=timezone.utc),  # Idéalement depuis metadata
            thread_url=metadata.get("url"),
            reply_count=metadata.get("reply_count", 0),
            relevance_score=score,
        )


async def enrich_cluster(
    cluster: ErrorCluster,
    client: AirweaveClient | None = None,
) -> ContextResult:
    """
    Enrichit un cluster d'erreurs avec du contexte.

    Construit une requête de recherche à partir de l'erreur
    et récupère le contexte pertinent via Airweave.

    Args:
        cluster: Le cluster à enrichir
        client: Client Airweave (optionnel, en crée un si absent)

    Returns:
        ContextResult avec le cluster et son contexte
    """
    error = cluster.representative_error

    # Construit la requête de recherche
    # On utilise le titre de l'erreur + le culprit pour plus de contexte
    query_parts = [error.title]
    if error.culprit:
        query_parts.append(error.culprit)

    query = " ".join(query_parts)

    # Recherche le contexte
    if client:
        context = await client.search(query)
    else:
        async with AirweaveClient() as new_client:
            context = await new_client.search(query)

    return ContextResult(cluster=cluster, context=context)


async def enrich_clusters(
    clusters: list[ErrorCluster],
) -> list[ContextResult]:
    """
    Enrichit une liste de clusters avec du contexte.

    Utilise un seul client Airweave pour toutes les recherches
    (plus efficace que d'en créer un par cluster).
    """
    if not clusters:
        return []

    results = []

    async with AirweaveClient() as client:
        for cluster in clusters:
            result = await enrich_cluster(cluster, client)
            results.append(result)

    return results
