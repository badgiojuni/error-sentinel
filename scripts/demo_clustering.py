#!/usr/bin/env python3
"""
Démonstration du clustering sémantique.

Usage:
    python scripts/demo_clustering.py

Ce script montre comment le clustering regroupe des erreurs similaires.
"""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.clustering import cluster_errors, compute_embeddings, cosine_similarity
from src.ingestion import RawError

console = Console()


def create_sample_errors() -> list[RawError]:
    """Crée des erreurs de test pour la démonstration."""
    now = datetime.now(tz=timezone.utc)

    return [
        # Groupe 1: Erreurs TypeError sur undefined
        RawError(
            id="1", short_id="APP-001",
            title="TypeError: Cannot read property 'name' of undefined",
            culprit="app/components/UserProfile.js",
            count=150, user_count=45,
            first_seen=now, last_seen=now, project="frontend",
        ),
        RawError(
            id="2", short_id="APP-002",
            title="TypeError: Cannot read property 'email' of undefined",
            culprit="app/components/UserSettings.js",
            count=89, user_count=32,
            first_seen=now, last_seen=now, project="frontend",
        ),
        RawError(
            id="3", short_id="APP-003",
            title="TypeError: Cannot read property 'id' of undefined",
            culprit="app/components/UserCard.js",
            count=45, user_count=18,
            first_seen=now, last_seen=now, project="frontend",
        ),

        # Groupe 2: Erreurs de connexion base de données
        RawError(
            id="4", short_id="API-001",
            title="ConnectionError: Database connection refused",
            culprit="api/db/connection.py",
            count=230, user_count=120,
            first_seen=now, last_seen=now, project="backend",
        ),
        RawError(
            id="5", short_id="API-002",
            title="ConnectionError: PostgreSQL connection timeout",
            culprit="api/db/pool.py",
            count=78, user_count=45,
            first_seen=now, last_seen=now, project="backend",
        ),

        # Groupe 3: Erreurs d'authentification
        RawError(
            id="6", short_id="AUTH-001",
            title="AuthenticationError: Invalid JWT token",
            culprit="api/auth/middleware.py",
            count=320, user_count=200,
            first_seen=now, last_seen=now, project="backend",
        ),
        RawError(
            id="7", short_id="AUTH-002",
            title="AuthenticationError: JWT token expired",
            culprit="api/auth/verify.py",
            count=180, user_count=95,
            first_seen=now, last_seen=now, project="backend",
        ),

        # Erreur isolée (outlier)
        RawError(
            id="8", short_id="API-003",
            title="MemoryError: Unable to allocate 2.5 GB for array",
            culprit="api/ml/predict.py",
            count=12, user_count=3,
            first_seen=now, last_seen=now, project="backend",
        ),
    ]


def demo_embeddings() -> None:
    """Démontre le calcul des embeddings et la similarité."""
    console.print(Panel(
        "[bold]Démonstration des Embeddings[/bold]\n\n"
        "Un embedding est un vecteur numérique représentant le sens d'un texte.\n"
        "Les textes similaires ont des vecteurs proches.",
        border_style="cyan"
    ))

    # Exemples de textes
    texts = [
        "TypeError: Cannot read property of undefined",
        "TypeError: Cannot read property of null",
        "ConnectionError: Database connection refused",
        "ConnectionError: Redis connection timeout",
    ]

    console.print("\n[cyan]Textes à comparer:[/cyan]")
    for i, text in enumerate(texts):
        console.print(f"  [{i}] {text}")

    # Calcule les embeddings
    console.print("\n[cyan]Calcul des embeddings...[/cyan]")
    embeddings = compute_embeddings(texts)
    console.print(f"  Dimension des vecteurs: {embeddings.shape[1]}")

    # Matrice de similarité
    console.print("\n[cyan]Matrice de similarité cosinus:[/cyan]")
    table = Table()
    table.add_column("", style="bold")
    for i in range(len(texts)):
        table.add_column(f"[{i}]", justify="center")

    for i in range(len(texts)):
        row = [f"[{i}]"]
        for j in range(len(texts)):
            sim = cosine_similarity(embeddings[i], embeddings[j])
            # Coloration selon la similarité
            if sim > 0.8:
                color = "green"
            elif sim > 0.5:
                color = "yellow"
            else:
                color = "red"
            row.append(f"[{color}]{sim:.2f}[/{color}]")
        table.add_row(*row)

    console.print(table)
    console.print("\n[dim]Légende: [green]>0.8 très similaire[/green] | [yellow]>0.5 similaire[/yellow] | [red]<0.5 différent[/red][/dim]")


def demo_clustering() -> None:
    """Démontre le clustering des erreurs."""
    console.print(Panel(
        "[bold]Démonstration du Clustering[/bold]\n\n"
        "DBSCAN regroupe automatiquement les erreurs similaires\n"
        "sans avoir besoin de spécifier le nombre de groupes.",
        border_style="green"
    ))

    errors = create_sample_errors()

    console.print(f"\n[cyan]Erreurs en entrée: {len(errors)}[/cyan]")
    for error in errors:
        console.print(f"  • {error.short_id}: {error.title[:60]}...")

    console.print("\n[cyan]Clustering en cours...[/cyan]")
    clusters = cluster_errors(errors, similarity_threshold=0.65)

    console.print(f"\n[green]Résultat: {len(clusters)} clusters trouvés[/green]\n")

    for cluster in clusters:
        # Couleur selon la taille
        if cluster.size > 2:
            style = "bold green"
        elif cluster.size > 1:
            style = "yellow"
        else:
            style = "dim"

        console.print(Panel(
            f"[bold]{cluster.representative_error.title}[/bold]\n\n"
            f"[cyan]Erreurs regroupées:[/cyan] {cluster.size}\n"
            f"[cyan]Total occurrences:[/cyan] {cluster.total_count}\n"
            f"[cyan]Utilisateurs impactés:[/cyan] {cluster.total_users}\n\n"
            f"[dim]Membres:[/dim]\n" +
            "\n".join(f"  • {e.short_id}: {e.title[:50]}..." for e in cluster.errors),
            title=f"Cluster #{cluster.id}",
            border_style=style,
        ))


def main() -> None:
    """Point d'entrée."""
    console.print("\n[bold blue]═══ DÉMONSTRATION DU CLUSTERING SÉMANTIQUE ═══[/bold blue]\n")

    # Partie 1: Embeddings
    demo_embeddings()

    console.print("\n" + "─" * 60 + "\n")

    # Partie 2: Clustering
    demo_clustering()

    console.print("\n[bold blue]═══ FIN DE LA DÉMONSTRATION ═══[/bold blue]\n")


if __name__ == "__main__":
    main()
