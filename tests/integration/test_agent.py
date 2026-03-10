"""
Tests d'intégration pour l'agent.

DIFFÉRENCE: Tests unitaires vs Tests d'intégration

Tests UNITAIRES (tests/unit/):
- Testent une fonction/classe isolée
- Mockent les dépendances externes
- Rapides (< 1 seconde)
- Exemple: tester que SentryIssue.to_raw_error() fonctionne

Tests d'INTÉGRATION (tests/integration/):
- Testent plusieurs composants ensemble
- Peuvent utiliser de vraies connexions (ou des mocks réalistes)
- Plus lents (quelques secondes)
- Exemple: tester le pipeline complet ingestion → processing

POURQUOI les deux ?
- Unitaires: feedback rapide pendant le développement
- Intégration: confiance que les composants fonctionnent ensemble
"""

import pytest

from src.agent.main import _filter_new_errors, ingest_errors, run_scan_cycle
from src.ingestion import RawError
from datetime import datetime, timezone


class TestFilterNewErrors:
    """Tests pour le filtrage des erreurs déjà traitées."""

    def test_filters_duplicate_errors(self) -> None:
        """Vérifie que les erreurs déjà vues sont filtrées."""
        # Crée des erreurs de test
        error1 = RawError(
            id="err-001",
            short_id="P-1",
            title="Error 1",
            first_seen=datetime.now(tz=timezone.utc),
            last_seen=datetime.now(tz=timezone.utc),
            project="test",
        )
        error2 = RawError(
            id="err-002",
            short_id="P-2",
            title="Error 2",
            first_seen=datetime.now(tz=timezone.utc),
            last_seen=datetime.now(tz=timezone.utc),
            project="test",
        )

        # Premier appel: toutes les erreurs sont nouvelles
        new_errors = _filter_new_errors([error1, error2])
        assert len(new_errors) == 2

        # Deuxième appel avec les mêmes erreurs: aucune nouvelle
        new_errors = _filter_new_errors([error1, error2])
        assert len(new_errors) == 0

        # Troisième appel avec une nouvelle erreur
        error3 = RawError(
            id="err-003",
            short_id="P-3",
            title="Error 3",
            first_seen=datetime.now(tz=timezone.utc),
            last_seen=datetime.now(tz=timezone.utc),
            project="test",
        )
        new_errors = _filter_new_errors([error1, error3])
        assert len(new_errors) == 1
        assert new_errors[0].id == "err-003"


class TestRunScanCycle:
    """Tests pour le cycle de scan complet."""

    @pytest.mark.asyncio
    async def test_scan_cycle_returns_stats(self) -> None:
        """Vérifie que run_scan_cycle retourne des statistiques."""
        stats = await run_scan_cycle()

        # Vérifie la structure des stats
        assert "cycle_start" in stats
        assert "errors_ingested" in stats
        assert "errors_clustered" in stats
        assert "alerts_sent" in stats
        assert "duration_seconds" in stats

        # La durée doit être positive
        assert stats["duration_seconds"] >= 0

    @pytest.mark.asyncio
    async def test_scan_cycle_handles_no_config(self) -> None:
        """Vérifie que le scan gère l'absence de config Sentry."""
        # Note: En l'absence de SENTRY_AUTH_TOKEN, le scan doit
        # continuer sans erreur (juste un warning)
        stats = await run_scan_cycle()

        # Le scan doit compléter même sans Sentry
        assert stats is not None
        assert "duration_seconds" in stats
