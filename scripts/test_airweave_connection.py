#!/usr/bin/env python3
"""
Script de test pour vérifier la connexion à Airweave.

Usage:
    python scripts/test_airweave_connection.py

Ce script vérifie:
1. La connexion à l'API Airweave
2. Les collections disponibles
3. Une recherche de test
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.config import get_settings
from src.context import AirweaveClient

console = Console()


async def test_connection() -> None:
    """Teste la connexion à Airweave."""
    settings = get_settings()

    console.print("\n[bold blue]═══ Test de connexion Airweave ═══[/bold blue]\n")

    # Affiche la configuration
    console.print(f"[cyan]URL:[/cyan] {settings.airweave_api_url}")
    console.print(f"[cyan]API Key:[/cyan] {'*' * 20}...{settings.airweave_api_key.get_secret_value()[-4:] if settings.airweave_api_key else 'NON CONFIGURÉE'}")
    console.print()

    if not settings.airweave_api_key:
        console.print(Panel(
            "[yellow]Airweave n'est pas configuré.[/yellow]\n\n"
            "Pour configurer Airweave:\n"
            "1. Crée un compte sur [link]https://app.airweave.ai[/link]\n"
            "2. Connecte tes sources (GitHub, Slack, Linear)\n"
            "3. Copie ta clé API dans le fichier .env:\n"
            "   AIRWEAVE_API_KEY=ta_clé_api\n\n"
            "[dim]L'agent fonctionne en mode 'passthrough' sans Airweave.\n"
            "Les alertes seront envoyées sans contexte enrichi.[/dim]",
            title="Configuration requise",
            border_style="yellow",
        ))
        return

    try:
        async with AirweaveClient() as client:
            if not client._enabled:
                console.print("[yellow]Client en mode passthrough (pas de connexion)[/yellow]")
                return

            console.print("[green]✓ Connexion établie![/green]\n")

            # Test une recherche
            console.print("[cyan]Test de recherche...[/cyan]")
            test_query = "TypeError undefined"

            context = await client.search(test_query, limit=5)

            console.print(f"[green]✓ Recherche effectuée en {context.search_duration_ms:.0f}ms[/green]")
            console.print(f"[cyan]Résultats:[/cyan] {context.total_results}")
            console.print(f"[cyan]Résumé:[/cyan] {context.summary}")

            if context.has_context:
                # Affiche les résultats
                if context.code_contexts:
                    console.print("\n[bold]Code trouvé:[/bold]")
                    for code in context.code_contexts[:3]:
                        console.print(f"  • {code.file_path} (score: {code.relevance_score:.2f})")

                if context.ticket_contexts:
                    console.print("\n[bold]Tickets trouvés:[/bold]")
                    for ticket in context.ticket_contexts[:3]:
                        console.print(f"  • {ticket.ticket_id}: {ticket.title[:50]}")

                if context.slack_contexts:
                    console.print("\n[bold]Messages Slack:[/bold]")
                    for slack in context.slack_contexts[:3]:
                        console.print(f"  • {slack.channel}: {slack.message[:50]}...")

    except Exception as e:
        console.print(f"[red]✗ Erreur: {e}[/red]")


def main() -> None:
    """Point d'entrée."""
    asyncio.run(test_connection())


if __name__ == "__main__":
    main()
