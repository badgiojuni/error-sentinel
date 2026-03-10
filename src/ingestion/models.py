"""
Modèles de données pour les erreurs ingérées.

POURQUOI des modèles Pydantic ?
- Validation automatique des données reçues de l'API
- Documentation intégrée (les types servent de doc)
- Sérialisation/désérialisation JSON automatique
- Autocomplétion dans l'IDE

CONCEPT CLÉ: On définit notre propre modèle "RawError" plutôt que
d'utiliser directement la structure Sentry. Cela permet de :
1. Abstraire la source (Sentry, Azure, autre) derrière une interface commune
2. Ne garder que les champs dont on a besoin
3. Faciliter les tests avec des données mockées
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class ErrorLevel(str, Enum):
    """Niveaux de sévérité des erreurs (terminologie Sentry).

    POURQUOI un Enum ?
    - Limite les valeurs possibles (pas de typos)
    - Autocomplétion dans l'IDE
    - Validation automatique par Pydantic
    """

    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    FATAL = "fatal"


class ErrorStatus(str, Enum):
    """Statut de l'issue dans Sentry."""

    UNRESOLVED = "unresolved"
    RESOLVED = "resolved"
    IGNORED = "ignored"


class RawError(BaseModel):
    """
    Représentation normalisée d'une erreur ingérée.

    Cette classe est le "contrat" entre le module d'ingestion et
    le reste de l'application. Peu importe la source (Sentry, Azure),
    les erreurs sont converties en ce format commun.
    """

    # === Identifiants ===
    id: str = Field(description="ID unique de l'issue dans la source")
    short_id: str = Field(description="ID court lisible (ex: PROJECT-123)")

    # === Contenu de l'erreur ===
    title: str = Field(description="Titre/message principal de l'erreur")
    culprit: str | None = Field(
        default=None,
        description="Fonction/fichier responsable (ex: 'app.views.login')"
    )
    level: ErrorLevel = Field(default=ErrorLevel.ERROR)
    status: ErrorStatus = Field(default=ErrorStatus.UNRESOLVED)

    # === Métriques ===
    count: int = Field(
        default=1,
        ge=0,
        description="Nombre d'occurrences de cette erreur"
    )
    user_count: int = Field(
        default=0,
        ge=0,
        description="Nombre d'utilisateurs impactés"
    )

    # === Timestamps ===
    first_seen: datetime = Field(description="Première occurrence")
    last_seen: datetime = Field(description="Dernière occurrence")

    # === Métadonnées ===
    project: str = Field(description="Nom du projet source")
    platform: str | None = Field(
        default=None,
        description="Plateforme (python, javascript, etc.)"
    )
    permalink: str | None = Field(
        default=None,
        description="Lien direct vers l'erreur dans Sentry"
    )

    # === Données brutes (pour debug) ===
    raw_data: dict | None = Field(
        default=None,
        description="Données brutes de l'API (utile pour le debug)"
    )

    @property
    def is_new(self) -> bool:
        """Retourne True si l'erreur est apparue récemment (< 1 heure)."""
        age = datetime.now(tz=self.first_seen.tzinfo) - self.first_seen
        return age.total_seconds() < 3600

    @property
    def is_high_volume(self) -> bool:
        """Retourne True si l'erreur a beaucoup d'occurrences (> 100)."""
        return self.count > 100


class SentryIssue(BaseModel):
    """
    Modèle correspondant exactement à la réponse de l'API Sentry.

    POURQUOI deux modèles (SentryIssue et RawError) ?
    - SentryIssue: reflète exactement l'API Sentry (pour la désérialisation)
    - RawError: notre format normalisé (indépendant de la source)

    On parse d'abord en SentryIssue, puis on convertit en RawError.
    """

    id: str
    shortId: str
    title: str
    culprit: str | None = None
    level: str = "error"
    status: str = "unresolved"
    count: str  # Sentry renvoie un string, pas un int !
    userCount: int = 0
    firstSeen: datetime
    lastSeen: datetime
    project: dict
    platform: str | None = None
    permalink: str | None = None

    def to_raw_error(self) -> RawError:
        """Convertit une issue Sentry en notre format normalisé."""
        return RawError(
            id=self.id,
            short_id=self.shortId,
            title=self.title,
            culprit=self.culprit,
            level=ErrorLevel(self.level) if self.level in ErrorLevel.__members__.values() else ErrorLevel.ERROR,
            status=ErrorStatus(self.status) if self.status in ErrorStatus.__members__.values() else ErrorStatus.UNRESOLVED,
            count=int(self.count),  # Conversion string -> int
            user_count=self.userCount,
            first_seen=self.firstSeen,
            last_seen=self.lastSeen,
            project=self.project.get("slug", "unknown"),
            platform=self.platform,
            permalink=self.permalink,
            raw_data=self.model_dump(),  # Garde les données brutes
        )
