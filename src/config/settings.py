"""
Gestion de la configuration via Pydantic Settings.

POURQUOI Pydantic Settings ?
- Validation automatique des types au démarrage
- Support natif des fichiers .env
- Valeurs par défaut documentées
- Erreurs claires si une variable obligatoire manque

CONCEPT CLÉ: Les secrets ne doivent JAMAIS être dans le code.
Ils sont chargés depuis des variables d'environnement ou un fichier .env
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration principale de l'application.

    Les valeurs sont chargées dans cet ordre de priorité:
    1. Variables d'environnement
    2. Fichier .env
    3. Valeurs par défaut définies ici
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # Ignore les variables non définies
    )

    # === Application ===
    app_name: str = "error-sentinel"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = Field(default=True, description="Active le mode debug avec logs verbeux")

    # === Scheduling ===
    scan_interval_minutes: int = Field(
        default=5,
        ge=1,
        le=60,
        description="Intervalle entre chaque scan des logs (en minutes)"
    )

    # === Sentry (Source de logs - Phase 1.2) ===
    sentry_dsn: SecretStr | None = Field(
        default=None,
        description="DSN Sentry pour récupérer les erreurs"
    )
    sentry_org_slug: str | None = None
    sentry_project_slug: str | None = None
    sentry_auth_token: SecretStr | None = None

    # === Azure Log Analytics (Alternative - Phase 1.2) ===
    azure_workspace_id: str | None = None
    azure_shared_key: SecretStr | None = None

    # === Airweave (Phase 2.2) ===
    airweave_api_url: str = Field(
        default="http://localhost:8080",
        description="URL de l'instance Airweave (locale ou cloud)"
    )
    airweave_api_key: SecretStr | None = None

    # === Slack (Phase 3.2) ===
    slack_bot_token: SecretStr | None = Field(
        default=None,
        description="Token du bot Slack (xoxb-...)"
    )
    slack_alert_channel: str = Field(
        default="#alerts-errors",
        description="Canal Slack pour les alertes"
    )

    # === Sévérité et Alerting ===
    severity_s1_threshold: int = Field(
        default=100,
        description="Nombre d'occurrences pour déclencher une alerte S1 (critique)"
    )
    severity_s2_threshold: int = Field(default=50)
    severity_s3_threshold: int = Field(default=10)

    # === Embedding Model (Phase 2.1) ===
    embedding_model: str = Field(
        default="all-MiniLM-L6-v2",
        description="Modèle Sentence Transformers pour le clustering sémantique"
    )


@lru_cache
def get_settings() -> Settings:
    """Retourne l'instance singleton des settings.

    POURQUOI @lru_cache ?
    - Évite de recharger la configuration à chaque appel
    - Le fichier .env n'est lu qu'une seule fois
    - Pattern classique pour les singletons en Python
    """
    return Settings()
