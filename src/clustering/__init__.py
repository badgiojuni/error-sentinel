"""
Module de clustering sémantique des erreurs.

Ce module permet de regrouper les erreurs similaires en clusters
basés sur la similarité sémantique de leurs messages.

Composants:
- embeddings: Génération de vecteurs à partir du texte
- clusterer: Algorithme de clustering (DBSCAN)
"""

from src.clustering.clusterer import ErrorCluster, cluster_errors, find_similar_errors
from src.clustering.embeddings import (
    compute_embeddings,
    compute_error_embeddings,
    compute_similarity_matrix,
    cosine_similarity,
    get_embedding_model,
)

__all__ = [
    # Clustering
    "ErrorCluster",
    "cluster_errors",
    "find_similar_errors",
    # Embeddings
    "get_embedding_model",
    "compute_embeddings",
    "compute_error_embeddings",
    "compute_similarity_matrix",
    "cosine_similarity",
]
