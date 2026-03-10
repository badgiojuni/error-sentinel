"""
Client HTTP pour l'API Sentry.

CONCEPTS CLÉS ABORDÉS:

1. HTTPX vs Requests
   - httpx supporte async nativement (requests ne le fait pas)
   - API similaire à requests, donc facile à apprendre
   - Meilleure gestion des timeouts et du HTTP/2

2. Pattern "Client" avec context manager
   - __aenter__/__aexit__ permettent d'utiliser "async with"
   - Garantit la fermeture propre des connexions HTTP
   - Réutilise les connexions (connection pooling)

3. Retry avec backoff exponentiel (via tenacity)
   - Les APIs peuvent avoir des rate limits ou des erreurs transitoires
   - On réessaie automatiquement avec des délais croissants
   - Évite de perdre des données à cause d'un timeout ponctuel
"""

from datetime import datetime, timedelta, timezone

import httpx
import structlog
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.config import get_settings
from src.ingestion.models import RawError, SentryIssue

logger = structlog.get_logger(__name__)


class SentryAPIError(Exception):
    """Exception levée quand l'API Sentry renvoie une erreur."""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(f"Sentry API Error {status_code}: {message}")


class SentryClient:
    """
    Client pour interagir avec l'API Sentry.

    Usage:
        async with SentryClient() as client:
            errors = await client.get_recent_issues()
            for error in errors:
                print(error.title)

    POURQUOI un context manager async ?
    - Gère automatiquement l'ouverture/fermeture du client HTTP
    - Évite les fuites de connexions
    - Pattern standard pour les ressources réseau
    """

    # URL de base de l'API Sentry (cloud)
    BASE_URL = "https://sentry.io/api/0"

    def __init__(
        self,
        auth_token: str | None = None,
        org_slug: str | None = None,
        project_slug: str | None = None,
    ):
        """
        Initialise le client Sentry.

        Args:
            auth_token: Token d'authentification Sentry (Bearer token)
            org_slug: Slug de l'organisation (ex: "my-company")
            project_slug: Slug du projet (ex: "backend-api")

        Si non fournis, les valeurs sont lues depuis la configuration.
        """
        settings = get_settings()

        self.auth_token = auth_token or (
            settings.sentry_auth_token.get_secret_value()
            if settings.sentry_auth_token
            else None
        )
        self.org_slug = org_slug or settings.sentry_org_slug
        self.project_slug = project_slug or settings.sentry_project_slug

        # Validation
        if not self.auth_token:
            raise ValueError("SENTRY_AUTH_TOKEN est requis")
        if not self.org_slug:
            raise ValueError("SENTRY_ORG_SLUG est requis")
        if not self.project_slug:
            raise ValueError("SENTRY_PROJECT_SLUG est requis")

        # Le client HTTP sera créé dans __aenter__
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "SentryClient":
        """Crée le client HTTP avec les headers d'authentification."""
        self._client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={
                "Authorization": f"Bearer {self.auth_token}",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(30.0),  # 30 secondes de timeout
        )
        logger.debug("sentry_client_connected", org=self.org_slug, project=self.project_slug)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:  # noqa: ANN001
        """Ferme proprement le client HTTP."""
        if self._client:
            await self._client.aclose()
            logger.debug("sentry_client_disconnected")

    @retry(
        # Réessaie sur les erreurs réseau ou les erreurs 5xx
        retry=retry_if_exception_type((httpx.HTTPError, SentryAPIError)),
        # Maximum 3 tentatives
        stop=stop_after_attempt(3),
        # Attente exponentielle: 1s, 2s, 4s
        wait=wait_exponential(multiplier=1, min=1, max=10),
        # Log les retries
        before_sleep=lambda retry_state: logger.warning(
            "sentry_api_retry",
            attempt=retry_state.attempt_number,
            wait=retry_state.next_action.sleep,
        ),
    )
    async def _request(self, method: str, endpoint: str, **kwargs) -> dict | list:
        """
        Effectue une requête HTTP vers l'API Sentry.

        POURQUOI centraliser les requêtes ici ?
        - Gestion uniforme des erreurs
        - Retry automatique
        - Logging cohérent
        - Un seul endroit à modifier si l'API change
        """
        if not self._client:
            raise RuntimeError("Client not connected. Use 'async with SentryClient() as client:'")

        response = await self._client.request(method, endpoint, **kwargs)

        # Log la requête
        logger.debug(
            "sentry_api_request",
            method=method,
            endpoint=endpoint,
            status_code=response.status_code,
        )

        # Gestion des erreurs
        if response.status_code == 401:
            raise SentryAPIError(401, "Token d'authentification invalide")
        if response.status_code == 403:
            raise SentryAPIError(403, "Permissions insuffisantes pour cette ressource")
        if response.status_code == 404:
            raise SentryAPIError(404, f"Ressource non trouvée: {endpoint}")
        if response.status_code == 429:
            raise SentryAPIError(429, "Rate limit atteint. Réessayez plus tard.")
        if response.status_code >= 500:
            raise SentryAPIError(response.status_code, "Erreur serveur Sentry")

        response.raise_for_status()
        return response.json()

    async def get_recent_issues(
        self,
        hours: int = 24,
        limit: int = 100,
        status: str = "unresolved",
    ) -> list[RawError]:
        """
        Récupère les issues récentes d'un projet Sentry.

        Args:
            hours: Nombre d'heures à remonter (défaut: 24h)
            limit: Nombre maximum d'issues à récupérer
            status: Filtre par statut (unresolved, resolved, ignored)

        Returns:
            Liste de RawError normalisées

        CONCEPT: Pagination
        L'API Sentry utilise la pagination par curseur. Pour simplifier,
        on récupère seulement la première page. En production, on
        implémenterait la pagination complète.
        """
        # Calcul de la date de début
        since = datetime.now(tz=timezone.utc) - timedelta(hours=hours)

        endpoint = f"/projects/{self.org_slug}/{self.project_slug}/issues/"
        params = {
            "query": f"is:{status} firstSeen:>={since.isoformat()}",
            "limit": limit,
            "sort": "date",  # Trier par date de dernière occurrence
        }

        logger.info(
            "fetching_sentry_issues",
            org=self.org_slug,
            project=self.project_slug,
            since=since.isoformat(),
            limit=limit,
        )

        data = await self._request("GET", endpoint, params=params)

        # Convertir les issues Sentry en notre format normalisé
        errors: list[RawError] = []
        for issue_data in data:
            try:
                sentry_issue = SentryIssue.model_validate(issue_data)
                errors.append(sentry_issue.to_raw_error())
            except Exception as e:
                # Log l'erreur mais continue avec les autres issues
                logger.warning(
                    "failed_to_parse_sentry_issue",
                    issue_id=issue_data.get("id"),
                    error=str(e),
                )

        logger.info("sentry_issues_fetched", count=len(errors))
        return errors

    async def get_issue_details(self, issue_id: str) -> dict:
        """
        Récupère les détails complets d'une issue.

        Utile pour obtenir la stack trace, les tags, etc.
        """
        endpoint = f"/issues/{issue_id}/"
        return await self._request("GET", endpoint)

    async def get_latest_event(self, issue_id: str) -> dict:
        """
        Récupère le dernier événement d'une issue.

        Contient la stack trace complète, les variables locales, etc.
        """
        endpoint = f"/issues/{issue_id}/events/latest/"
        return await self._request("GET", endpoint)


# === Fonction utilitaire pour usage simple ===


async def fetch_recent_errors(hours: int = 24) -> list[RawError]:
    """
    Fonction de haut niveau pour récupérer les erreurs récentes.

    Usage:
        errors = await fetch_recent_errors(hours=6)
        for error in errors:
            print(f"{error.short_id}: {error.title} ({error.count} occurrences)")
    """
    async with SentryClient() as client:
        return await client.get_recent_issues(hours=hours)
