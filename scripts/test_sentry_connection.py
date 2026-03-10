#!/usr/bin/env python3
"""
Script de test pour vérifier la connexion à l'API Sentry.

Usage:
    python scripts/test_sentry_connection.py

Avant d'exécuter:
    1. Copier .env.example vers .env
    2. Remplir SENTRY_AUTH_TOKEN, SENTRY_ORG_SLUG, SENTRY_PROJECT_SLUG

Ce script est utile pour:
    - Vérifier que les credentials sont corrects
    - Explorer la structure des données Sentry
    - Débugger les problèmes de connexion
"""

import asyncio
import sys
from pathlib import Path

# Ajoute le répertoire racine au path pour les imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.table import Table

from src.config import get_settings
from src.ingestion import SentryAPIError, SentryClient

console = Console()


async def test_connection() -> None:
    """Teste la connexion à Sentry et affiche les issues récentes."""
    settings = get_settings()

    console.print("\n[bold blue]═══ Test de connexion Sentry ═══[/bold blue]\n")

    # Affiche la configuration (sans le token complet)
    console.print(f"[cyan]Organisation:[/cyan] {settings.sentry_org_slug}")
    console.print(f"[cyan]Projet:[/cyan] {settings.sentry_project_slug}")
    console.print(f"[cyan]Token:[/cyan] {'*' * 20}...{settings.sentry_auth_token.get_secret_value()[-4:] if settings.sentry_auth_token else 'NON CONFIGURÉ'}")
    console.print()

    try:
        async with SentryClient() as client:
            console.print("[green]✓ Connexion établie avec succès![/green]\n")

            # Récupère les issues des dernières 24h
            console.print("[cyan]Récupération des issues des dernières 24h...[/cyan]")
            errors = await client.get_recent_issues(hours=24, limit=10)

            if not errors:
                console.print("[yellow]Aucune issue trouvée dans les dernières 24h.[/yellow]")
                console.print("C'est peut-être normal si le projet n'a pas d'erreurs récentes.")
                return

            # Affiche les résultats dans un tableau
            table = Table(title=f"Issues récentes ({len(errors)} trouvées)")
            table.add_column("ID", style="cyan", width=15)
            table.add_column("Titre", style="white", width=50)
            table.add_column("Niveau", style="yellow", width=10)
            table.add_column("Count", justify="right", style="red", width=8)
            table.add_column("Users", justify="right", style="magenta", width=8)

            for error in errors:
                # Tronque le titre si trop long
                title = error.title[:47] + "..." if len(error.title) > 50 else error.title
                table.add_row(
                    error.short_id,
                    title,
                    error.level.value,
                    str(error.count),
                    str(error.user_count),
                )

            console.print(table)

            # Affiche les détails du premier événement
            if errors:
                console.print("\n[bold]Détails de la première issue:[/bold]")
                first_error = errors[0]
                console.print(f"  [cyan]ID:[/cyan] {first_error.id}")
                console.print(f"  [cyan]Culprit:[/cyan] {first_error.culprit or 'N/A'}")
                console.print(f"  [cyan]First seen:[/cyan] {first_error.first_seen}")
                console.print(f"  [cyan]Last seen:[/cyan] {first_error.last_seen}")
                console.print(f"  [cyan]Permalink:[/cyan] {first_error.permalink}")

    except SentryAPIError as e:
        console.print(f"\n[red]✗ Erreur API Sentry:[/red] {e.message}")
        console.print(f"  [dim]Code HTTP: {e.status_code}[/dim]")

        if e.status_code == 401:
            console.print("\n[yellow]Conseil:[/yellow] Vérifiez que votre token est valide.")
            console.print("  Créez un nouveau token sur: https://sentry.io/settings/account/api/auth-tokens/")
        elif e.status_code == 403:
            console.print("\n[yellow]Conseil:[/yellow] Votre token n'a pas les permissions nécessaires.")
            console.print("  Scopes requis: project:read, event:read")
        elif e.status_code == 404:
            console.print("\n[yellow]Conseil:[/yellow] L'organisation ou le projet n'existe pas.")
            console.print(f"  Vérifiez: {settings.sentry_org_slug}/{settings.sentry_project_slug}")

    except ValueError as e:
        console.print(f"\n[red]✗ Erreur de configuration:[/red] {e}")
        console.print("\n[yellow]Conseil:[/yellow] Assurez-vous d'avoir configuré le fichier .env")
        console.print("  Variables requises: SENTRY_AUTH_TOKEN, SENTRY_ORG_SLUG, SENTRY_PROJECT_SLUG")


def main() -> None:
    """Point d'entrée du script."""
    asyncio.run(test_connection())


if __name__ == "__main__":
    main()
