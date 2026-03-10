"""
Modèles de données pour le contexte récupéré.

Ces modèles représentent les différents types de contexte
qu'Airweave peut récupérer pour enrichir une erreur.
"""

from datetime import datetime
from pydantic import BaseModel, Field


class CodeContext(BaseModel):
    """
    Contexte lié au code source (GitHub/GitLab).

    Représente un fichier, une fonction, ou un commit
    pertinent pour comprendre l'erreur.
    """

    source: str = Field(default="github", description="Source du code (github, gitlab)")
    file_path: str = Field(description="Chemin du fichier")
    line_number: int | None = Field(default=None, description="Numéro de ligne")
    code_snippet: str | None = Field(default=None, description="Extrait de code")

    # Informations sur le commit
    last_commit_sha: str | None = Field(default=None)
    last_commit_message: str | None = Field(default=None)
    last_commit_author: str | None = Field(default=None)
    last_commit_date: datetime | None = Field(default=None)

    # Lien direct
    url: str | None = Field(default=None, description="URL vers le fichier")

    # Score de pertinence (0-1)
    relevance_score: float = Field(default=0.0, ge=0, le=1)


class TicketContext(BaseModel):
    """
    Contexte lié aux tickets (Linear/Jira).

    Représente un ticket existant qui pourrait être
    lié à l'erreur.
    """

    source: str = Field(default="linear", description="Source du ticket (linear, jira)")
    ticket_id: str = Field(description="ID du ticket (ex: PROJ-123)")
    title: str = Field(description="Titre du ticket")
    status: str = Field(default="unknown", description="Statut (open, closed, in_progress)")
    priority: str | None = Field(default=None, description="Priorité")
    assignee: str | None = Field(default=None, description="Personne assignée")

    # Dates
    created_at: datetime | None = Field(default=None)
    updated_at: datetime | None = Field(default=None)

    # Contenu
    description: str | None = Field(default=None, description="Description du ticket")

    # Lien direct
    url: str | None = Field(default=None)

    # Score de pertinence
    relevance_score: float = Field(default=0.0, ge=0, le=1)


class SlackContext(BaseModel):
    """
    Contexte lié aux discussions Slack.

    Représente un message ou une conversation
    où l'erreur a été mentionnée.
    """

    source: str = Field(default="slack")
    channel: str = Field(description="Nom du canal (ex: #incidents)")
    author: str = Field(description="Auteur du message")
    message: str = Field(description="Contenu du message")
    timestamp: datetime = Field(description="Date du message")

    # Thread
    thread_url: str | None = Field(default=None, description="Lien vers le thread")
    reply_count: int = Field(default=0, description="Nombre de réponses")

    # Score de pertinence
    relevance_score: float = Field(default=0.0, ge=0, le=1)


class EnrichedContext(BaseModel):
    """
    Contexte complet récupéré pour une erreur.

    Agrège tous les types de contexte pertinents.
    """

    # Contextes trouvés
    code_contexts: list[CodeContext] = Field(default_factory=list)
    ticket_contexts: list[TicketContext] = Field(default_factory=list)
    slack_contexts: list[SlackContext] = Field(default_factory=list)

    # Métadonnées
    query_used: str = Field(description="Requête utilisée pour la recherche")
    search_duration_ms: float = Field(default=0, description="Durée de la recherche")
    total_results: int = Field(default=0, description="Nombre total de résultats")

    @property
    def has_context(self) -> bool:
        """Retourne True si au moins un contexte a été trouvé."""
        return bool(self.code_contexts or self.ticket_contexts or self.slack_contexts)

    @property
    def summary(self) -> str:
        """Génère un résumé du contexte trouvé."""
        parts = []
        if self.code_contexts:
            parts.append(f"{len(self.code_contexts)} fichier(s) code")
        if self.ticket_contexts:
            parts.append(f"{len(self.ticket_contexts)} ticket(s)")
        if self.slack_contexts:
            parts.append(f"{len(self.slack_contexts)} message(s) Slack")
        return ", ".join(parts) if parts else "Aucun contexte trouvé"
