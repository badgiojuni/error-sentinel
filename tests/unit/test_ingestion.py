"""
Tests unitaires pour le module d'ingestion.

CONCEPT CLÉ: Mocking des APIs externes
On ne veut PAS appeler la vraie API Sentry dans les tests unitaires car:
1. Les tests seraient lents (réseau)
2. Les tests seraient flaky (dépendants de Sentry)
3. On consommerait notre rate limit
4. On ne pourrait pas tester les cas d'erreur facilement

Solution: On "mock" (simule) les réponses HTTP avec des données fictives.
"""

from datetime import datetime, timezone

import pytest

from src.ingestion.models import ErrorLevel, ErrorStatus, RawError, SentryIssue


class TestRawError:
    """Tests pour le modèle RawError."""

    def test_create_raw_error(self) -> None:
        """Vérifie qu'on peut créer un RawError avec les champs requis."""
        error = RawError(
            id="12345",
            short_id="PROJ-123",
            title="TypeError: Cannot read property 'foo' of undefined",
            first_seen=datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc),
            last_seen=datetime(2024, 1, 15, 14, 30, tzinfo=timezone.utc),
            project="my-project",
        )

        assert error.id == "12345"
        assert error.short_id == "PROJ-123"
        assert error.level == ErrorLevel.ERROR  # Valeur par défaut
        assert error.count == 1  # Valeur par défaut

    def test_raw_error_is_high_volume(self) -> None:
        """Vérifie la propriété is_high_volume."""
        low_volume = RawError(
            id="1",
            short_id="P-1",
            title="Test",
            count=50,
            first_seen=datetime.now(tz=timezone.utc),
            last_seen=datetime.now(tz=timezone.utc),
            project="test",
        )
        assert low_volume.is_high_volume is False

        high_volume = RawError(
            id="2",
            short_id="P-2",
            title="Test",
            count=150,
            first_seen=datetime.now(tz=timezone.utc),
            last_seen=datetime.now(tz=timezone.utc),
            project="test",
        )
        assert high_volume.is_high_volume is True


class TestSentryIssue:
    """Tests pour la conversion SentryIssue -> RawError."""

    def test_sentry_issue_to_raw_error(self) -> None:
        """Vérifie la conversion d'une issue Sentry vers notre format."""
        # Simule une réponse de l'API Sentry
        sentry_data = {
            "id": "987654321",
            "shortId": "BACKEND-456",
            "title": "DatabaseError: Connection refused",
            "culprit": "app.database.connect",
            "level": "error",
            "status": "unresolved",
            "count": "42",  # Note: Sentry renvoie un string!
            "userCount": 15,
            "firstSeen": "2024-01-15T08:00:00Z",
            "lastSeen": "2024-01-15T16:00:00Z",
            "project": {"slug": "backend-api", "name": "Backend API"},
            "platform": "python",
            "permalink": "https://sentry.io/organizations/my-org/issues/987654321/",
        }

        # Parse en SentryIssue
        sentry_issue = SentryIssue.model_validate(sentry_data)

        # Convertit en RawError
        raw_error = sentry_issue.to_raw_error()

        # Vérifications
        assert raw_error.id == "987654321"
        assert raw_error.short_id == "BACKEND-456"
        assert raw_error.title == "DatabaseError: Connection refused"
        assert raw_error.culprit == "app.database.connect"
        assert raw_error.level == ErrorLevel.ERROR
        assert raw_error.status == ErrorStatus.UNRESOLVED
        assert raw_error.count == 42  # Converti en int
        assert raw_error.user_count == 15
        assert raw_error.project == "backend-api"
        assert raw_error.platform == "python"
        assert raw_error.permalink is not None

    def test_sentry_issue_with_missing_optional_fields(self) -> None:
        """Vérifie que les champs optionnels peuvent être absents."""
        minimal_data = {
            "id": "111",
            "shortId": "TEST-1",
            "title": "Error",
            "count": "1",
            "firstSeen": "2024-01-15T08:00:00Z",
            "lastSeen": "2024-01-15T08:00:00Z",
            "project": {"slug": "test"},
        }

        sentry_issue = SentryIssue.model_validate(minimal_data)
        raw_error = sentry_issue.to_raw_error()

        assert raw_error.culprit is None
        assert raw_error.platform is None
        assert raw_error.permalink is None


class TestErrorLevel:
    """Tests pour l'enum ErrorLevel."""

    def test_error_levels(self) -> None:
        """Vérifie les valeurs de l'enum."""
        assert ErrorLevel.DEBUG.value == "debug"
        assert ErrorLevel.ERROR.value == "error"
        assert ErrorLevel.FATAL.value == "fatal"

    def test_error_level_from_string(self) -> None:
        """Vérifie la conversion string -> enum."""
        assert ErrorLevel("error") == ErrorLevel.ERROR
        assert ErrorLevel("warning") == ErrorLevel.WARNING
