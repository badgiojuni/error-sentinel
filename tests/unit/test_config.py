"""
Tests unitaires pour la configuration.

POURQUOI tester la config ?
- Valide que les valeurs par défaut sont correctes
- Vérifie que les contraintes Pydantic fonctionnent
- Documente le comportement attendu
"""

import os
from unittest.mock import patch

import pytest

from src.config.settings import Settings


class TestSettings:
    """Tests pour la classe Settings."""

    def test_default_values(self) -> None:
        """Vérifie les valeurs par défaut sans variables d'environnement."""
        # On efface les variables d'environnement pour ce test
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings()

            assert settings.app_name == "error-sentinel"
            assert settings.environment == "development"
            assert settings.debug is True
            assert settings.scan_interval_minutes == 5

    def test_environment_override(self) -> None:
        """Vérifie que les variables d'environnement surchargent les défauts."""
        env_vars = {
            "ENVIRONMENT": "production",
            "DEBUG": "false",
            "SCAN_INTERVAL_MINUTES": "10",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            settings = Settings()

            assert settings.environment == "production"
            assert settings.debug is False
            assert settings.scan_interval_minutes == 10

    def test_scan_interval_validation(self) -> None:
        """Vérifie que scan_interval_minutes est entre 1 et 60."""
        # Valeur trop basse
        with patch.dict(os.environ, {"SCAN_INTERVAL_MINUTES": "0"}, clear=True):
            with pytest.raises(ValueError):
                Settings()

        # Valeur trop haute
        with patch.dict(os.environ, {"SCAN_INTERVAL_MINUTES": "100"}, clear=True):
            with pytest.raises(ValueError):
                Settings()

    def test_slack_channel_default(self) -> None:
        """Vérifie le canal Slack par défaut."""
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings()
            assert settings.slack_alert_channel == "#alerts-errors"

    def test_severity_thresholds(self) -> None:
        """Vérifie les seuils de sévérité par défaut."""
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings()

            assert settings.severity_s1_threshold == 100
            assert settings.severity_s2_threshold == 50
            assert settings.severity_s3_threshold == 10
            # S1 > S2 > S3 (cohérence)
            assert settings.severity_s1_threshold > settings.severity_s2_threshold
            assert settings.severity_s2_threshold > settings.severity_s3_threshold
