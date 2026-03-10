"""
Tests unitaires pour le module de clustering.
"""

from datetime import datetime, timezone

import numpy as np
import pytest

from src.clustering import (
    ErrorCluster,
    cluster_errors,
    compute_embeddings,
    cosine_similarity,
)
from src.ingestion import RawError


class TestEmbeddings:
    """Tests pour les fonctions d'embedding."""

    def test_compute_embeddings_returns_correct_shape(self) -> None:
        """Vérifie que les embeddings ont la bonne dimension."""
        texts = ["Hello world", "Bonjour le monde"]
        embeddings = compute_embeddings(texts)

        assert embeddings.shape[0] == 2  # 2 textes
        assert embeddings.shape[1] == 384  # Dimension du modèle MiniLM

    def test_compute_embeddings_empty_list(self) -> None:
        """Vérifie le comportement avec une liste vide."""
        embeddings = compute_embeddings([])
        assert len(embeddings) == 0

    def test_similar_texts_have_high_cosine_similarity(self) -> None:
        """Vérifie que des textes similaires ont une haute similarité."""
        texts = [
            "TypeError: Cannot read property of undefined",
            "TypeError: Cannot read property of null",
        ]
        embeddings = compute_embeddings(texts)

        similarity = cosine_similarity(embeddings[0], embeddings[1])

        # Ces textes sont similaires, la similarité devrait être > 0.6
        assert similarity > 0.6

    def test_different_texts_have_low_cosine_similarity(self) -> None:
        """Vérifie que des textes différents ont une basse similarité."""
        texts = [
            "TypeError: Cannot read property of undefined",
            "The weather is nice today",
        ]
        embeddings = compute_embeddings(texts)

        similarity = cosine_similarity(embeddings[0], embeddings[1])

        # Ces textes sont très différents, la similarité devrait être < 0.3
        assert similarity < 0.3


class TestClusterErrors:
    """Tests pour la fonction cluster_errors."""

    def _create_error(self, id: str, title: str, count: int = 1) -> RawError:
        """Helper pour créer des erreurs de test."""
        now = datetime.now(tz=timezone.utc)
        return RawError(
            id=id,
            short_id=f"TEST-{id}",
            title=title,
            count=count,
            first_seen=now,
            last_seen=now,
            project="test",
        )

    def test_cluster_single_error(self) -> None:
        """Vérifie le clustering d'une seule erreur."""
        errors = [self._create_error("1", "TypeError: undefined")]
        clusters = cluster_errors(errors)

        assert len(clusters) == 1
        assert clusters[0].size == 1

    def test_cluster_empty_list(self) -> None:
        """Vérifie le comportement avec une liste vide."""
        clusters = cluster_errors([])
        assert len(clusters) == 0

    def test_clusters_sorted_by_count(self) -> None:
        """Vérifie que les clusters sont triés par nombre d'occurrences."""
        errors = [
            self._create_error("1", "Small error", count=10),
            self._create_error("2", "Big error", count=100),
            self._create_error("3", "Medium error", count=50),
        ]
        clusters = cluster_errors(errors)

        # Les clusters devraient être triés par total_count décroissant
        counts = [c.total_count for c in clusters]
        assert counts == sorted(counts, reverse=True)


class TestErrorCluster:
    """Tests pour la classe ErrorCluster."""

    def test_error_cluster_properties(self) -> None:
        """Vérifie les propriétés calculées du cluster."""
        now = datetime.now(tz=timezone.utc)

        error1 = RawError(
            id="1", short_id="T-1", title="Error 1",
            count=50, user_count=20,
            first_seen=now, last_seen=now, project="test",
        )
        error2 = RawError(
            id="2", short_id="T-2", title="Error 2",
            count=30, user_count=15,
            first_seen=now, last_seen=now, project="test",
        )

        cluster = ErrorCluster(
            id=0,
            representative_error=error1,
            errors=[error1, error2],
        )

        assert cluster.size == 2
        assert cluster.total_count == 80
        assert cluster.total_users == 35
        assert cluster.title == "Error 1"
