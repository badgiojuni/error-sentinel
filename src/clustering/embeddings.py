"""
Génération d'embeddings pour les messages d'erreur.

CONCEPT CLÉ: Qu'est-ce qu'un Embedding ?

Un embedding est une représentation numérique (vecteur) d'un texte.
Les textes similaires ont des vecteurs proches dans l'espace.

Exemple:
    "TypeError: undefined"  → [0.2, -0.5, 0.8, ...]
    "TypeError: null"       → [0.3, -0.4, 0.7, ...]  ← Proche!
    "Connection refused"    → [-0.8, 0.1, -0.3, ...] ← Loin!

POURQUOI Sentence Transformers ?
- Modèles pré-entraînés de haute qualité
- Optimisés pour la similarité sémantique
- Faciles à utiliser (une ligne de code)
- Fonctionnent en local (pas d'API externe)

MODÈLE UTILISÉ: all-MiniLM-L6-v2
- Taille: 80 MB
- Dimension: 384
- Vitesse: ~14000 phrases/sec sur CPU
- Qualité: Excellent pour les textes courts (erreurs)
"""

import numpy as np
import structlog
from sentence_transformers import SentenceTransformer

from src.config import get_settings
from src.ingestion import RawError

logger = structlog.get_logger(__name__)

# Cache global du modèle (chargé une seule fois)
_model: SentenceTransformer | None = None


def get_embedding_model() -> SentenceTransformer:
    """
    Retourne le modèle d'embedding (singleton).

    POURQUOI un singleton ?
    - Le modèle prend ~2-3 secondes à charger
    - Il utilise ~300 MB de RAM
    - On veut le charger une seule fois et le réutiliser

    Le premier appel charge le modèle (lent).
    Les appels suivants retournent le modèle en cache (instantané).
    """
    global _model

    if _model is None:
        settings = get_settings()
        model_name = settings.embedding_model

        logger.info("loading_embedding_model", model=model_name)

        # Télécharge le modèle si nécessaire (première utilisation)
        # Ensuite, utilise le cache local (~/.cache/huggingface/)
        _model = SentenceTransformer(model_name)

        logger.info(
            "embedding_model_loaded",
            model=model_name,
            embedding_dimension=_model.get_sentence_embedding_dimension(),
        )

    return _model


def compute_embeddings(texts: list[str]) -> np.ndarray:
    """
    Calcule les embeddings pour une liste de textes.

    Args:
        texts: Liste de strings à encoder

    Returns:
        Matrice numpy de shape (n_texts, embedding_dim)
        Chaque ligne est l'embedding d'un texte.

    Exemple:
        >>> embeddings = compute_embeddings(["Hello", "World"])
        >>> embeddings.shape
        (2, 384)
    """
    if not texts:
        return np.array([])

    model = get_embedding_model()

    # encode() gère automatiquement le batching pour les grandes listes
    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        show_progress_bar=False,
        normalize_embeddings=True,  # Normalise pour la similarité cosinus
    )

    logger.debug("embeddings_computed", count=len(texts), shape=embeddings.shape)

    return embeddings


def compute_error_embeddings(errors: list[RawError]) -> np.ndarray:
    """
    Calcule les embeddings pour une liste d'erreurs.

    Combine le titre et le culprit pour une meilleure représentation.

    Args:
        errors: Liste de RawError

    Returns:
        Matrice d'embeddings (n_errors, embedding_dim)
    """
    # Construit un texte représentatif pour chaque erreur
    texts = []
    for error in errors:
        # Combine titre + culprit pour plus de contexte
        parts = [error.title]
        if error.culprit:
            parts.append(f"in {error.culprit}")
        texts.append(" ".join(parts))

    return compute_embeddings(texts)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """
    Calcule la similarité cosinus entre deux vecteurs.

    CONCEPT: Similarité Cosinus

    Mesure l'angle entre deux vecteurs (pas la distance).
    - 1.0 = identiques (angle de 0°)
    - 0.0 = orthogonaux (angle de 90°)
    - -1.0 = opposés (angle de 180°)

    Pour des textes, on considère généralement:
    - > 0.8 = très similaires
    - > 0.5 = similaires
    - < 0.3 = différents

    Note: Si les embeddings sont normalisés (norme = 1),
    la similarité cosinus = produit scalaire (plus rapide).
    """
    # Avec des vecteurs normalisés, c'est juste le produit scalaire
    return float(np.dot(a, b))


def compute_similarity_matrix(embeddings: np.ndarray) -> np.ndarray:
    """
    Calcule la matrice de similarité entre tous les embeddings.

    Args:
        embeddings: Matrice (n, dim)

    Returns:
        Matrice carrée (n, n) où M[i,j] = similarité(i, j)

    Exemple:
        >>> sim = compute_similarity_matrix(embeddings)
        >>> sim[0, 1]  # Similarité entre erreur 0 et erreur 1
        0.85
    """
    # Avec des embeddings normalisés: similarité = produit matriciel
    return np.dot(embeddings, embeddings.T)
