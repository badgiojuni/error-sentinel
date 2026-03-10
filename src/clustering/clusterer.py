"""
Clustering des erreurs par similarité sémantique.

CONCEPT: Pourquoi DBSCAN ?

Il existe plusieurs algorithmes de clustering:
- K-Means: Doit connaître le nombre de clusters à l'avance ❌
- Hierarchical: Lent pour beaucoup de données ❌
- DBSCAN: Trouve automatiquement le nombre de clusters ✓

DBSCAN (Density-Based Spatial Clustering):
- Ne nécessite pas de spécifier le nombre de clusters
- Identifie automatiquement les outliers (erreurs uniques)
- Fonctionne bien avec des données de taille variable

Paramètres:
- eps: Distance maximale entre deux points d'un même cluster
        (pour la similarité cosinus: 1 - similarité)
- min_samples: Minimum de points pour former un cluster
"""

from dataclasses import dataclass, field

import numpy as np
import structlog
from sklearn.cluster import DBSCAN

from src.clustering.embeddings import compute_error_embeddings, cosine_similarity
from src.ingestion import RawError

logger = structlog.get_logger(__name__)


@dataclass
class ErrorCluster:
    """
    Représente un groupe d'erreurs similaires.

    Un cluster contient:
    - Un titre représentatif (l'erreur la plus fréquente)
    - La liste des erreurs du cluster
    - Des métriques agrégées (count total, users impactés)
    """

    id: int
    representative_error: RawError  # L'erreur "principale" du cluster
    errors: list[RawError] = field(default_factory=list)

    @property
    def total_count(self) -> int:
        """Nombre total d'occurrences dans le cluster."""
        return sum(e.count for e in self.errors)

    @property
    def total_users(self) -> int:
        """Nombre total d'utilisateurs impactés."""
        return sum(e.user_count for e in self.errors)

    @property
    def size(self) -> int:
        """Nombre d'erreurs distinctes dans le cluster."""
        return len(self.errors)

    @property
    def title(self) -> str:
        """Titre du cluster (= titre de l'erreur représentative)."""
        return self.representative_error.title

    def __repr__(self) -> str:
        return f"ErrorCluster(id={self.id}, size={self.size}, total_count={self.total_count})"


def cluster_errors(
    errors: list[RawError],
    similarity_threshold: float = 0.75,
    min_cluster_size: int = 1,
) -> list[ErrorCluster]:
    """
    Regroupe les erreurs similaires en clusters.

    Args:
        errors: Liste des erreurs à clusterer
        similarity_threshold: Seuil de similarité (0.0 à 1.0)
                              Plus haut = clusters plus stricts
        min_cluster_size: Taille minimum d'un cluster

    Returns:
        Liste de ErrorCluster, triée par total_count décroissant

    ALGORITHME:
    1. Calcule les embeddings de chaque erreur
    2. Convertit la similarité en distance (1 - similarité)
    3. Applique DBSCAN pour trouver les clusters
    4. Crée des objets ErrorCluster avec les métadonnées
    """
    if not errors:
        return []

    if len(errors) == 1:
        # Cas trivial: une seule erreur = un seul cluster
        return [ErrorCluster(id=0, representative_error=errors[0], errors=errors)]

    logger.info("clustering_started", error_count=len(errors), threshold=similarity_threshold)

    # === Étape 1: Calcul des embeddings ===
    embeddings = compute_error_embeddings(errors)

    # === Étape 2: Conversion similarité → distance ===
    # DBSCAN utilise des distances, pas des similarités
    # Distance = 1 - similarité (donc distance ∈ [0, 2])
    # Pour un seuil de similarité de 0.75, eps = 1 - 0.75 = 0.25
    eps = 1.0 - similarity_threshold

    # === Étape 3: Clustering DBSCAN ===
    # metric="cosine" n'existe pas dans DBSCAN, on doit utiliser "precomputed"
    # ou calculer manuellement. Ici on utilise la distance euclidienne sur
    # des embeddings normalisés, ce qui est équivalent à la distance cosinus.
    clusterer = DBSCAN(
        eps=eps,
        min_samples=min_cluster_size,
        metric="euclidean",  # Sur embeddings normalisés ≈ cosinus
    )

    labels = clusterer.fit_predict(embeddings)

    # === Étape 4: Construction des clusters ===
    clusters_dict: dict[int, list[RawError]] = {}

    for error, label in zip(errors, labels):
        if label == -1:
            # -1 = outlier (erreur unique, ne correspond à aucun cluster)
            # On crée un cluster pour chaque outlier
            new_label = max(clusters_dict.keys(), default=-1) + 1
            clusters_dict[new_label] = [error]
        else:
            if label not in clusters_dict:
                clusters_dict[label] = []
            clusters_dict[label].append(error)

    # === Étape 5: Création des objets ErrorCluster ===
    clusters = []
    for cluster_id, cluster_errors in clusters_dict.items():
        # L'erreur représentative est celle avec le plus d'occurrences
        representative = max(cluster_errors, key=lambda e: e.count)

        cluster = ErrorCluster(
            id=cluster_id,
            representative_error=representative,
            errors=cluster_errors,
        )
        clusters.append(cluster)

    # Trie par nombre total d'occurrences (plus grave en premier)
    clusters.sort(key=lambda c: c.total_count, reverse=True)

    # Réassigne les IDs après le tri
    for i, cluster in enumerate(clusters):
        cluster.id = i

    logger.info(
        "clustering_complete",
        input_errors=len(errors),
        output_clusters=len(clusters),
        largest_cluster=clusters[0].size if clusters else 0,
    )

    return clusters


def find_similar_errors(
    target: RawError,
    candidates: list[RawError],
    threshold: float = 0.7,
    top_k: int = 5,
) -> list[tuple[RawError, float]]:
    """
    Trouve les erreurs les plus similaires à une erreur donnée.

    Utile pour:
    - Suggérer des erreurs liées
    - Trouver l'historique d'une erreur
    - Détecter les régressions

    Args:
        target: L'erreur de référence
        candidates: Les erreurs à comparer
        threshold: Similarité minimum pour être retourné
        top_k: Nombre maximum de résultats

    Returns:
        Liste de tuples (erreur, score_similarité), triée par score
    """
    if not candidates:
        return []

    # Calcule les embeddings
    target_embedding = compute_error_embeddings([target])[0]
    candidate_embeddings = compute_error_embeddings(candidates)

    # Calcule les similarités
    similarities = np.dot(candidate_embeddings, target_embedding)

    # Filtre et trie
    results = []
    for candidate, similarity in zip(candidates, similarities):
        if similarity >= threshold and candidate.id != target.id:
            results.append((candidate, float(similarity)))

    results.sort(key=lambda x: x[1], reverse=True)

    return results[:top_k]
