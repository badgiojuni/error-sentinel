#!/usr/bin/env python3
"""
Démonstration du scheduler avec un intervalle court.

Usage:
    python scripts/demo_scheduler.py

Ce script exécute le scheduler avec un intervalle de 30 secondes
pour démontrer l'exécution récurrente. Appuie sur Ctrl+C pour arrêter.

CONCEPTS DÉMONTRÉS:
1. APScheduler - Planification de tâches async
2. Gestion des signaux (SIGINT/SIGTERM) pour arrêt propre
3. Idempotence - les erreurs déjà traitées sont ignorées
"""

import asyncio
import signal
import sys
from datetime import datetime
from pathlib import Path

# Ajoute le répertoire racine au path
sys.path.insert(0, str(Path(__file__).parent.parent))

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from rich.console import Console
from rich.panel import Panel

from src.agent.main import run_scan_cycle

console = Console()

# Intervalle de démonstration (30 secondes au lieu de 5 minutes)
DEMO_INTERVAL_SECONDS = 30

scheduler: AsyncIOScheduler | None = None
scan_count = 0


def handle_shutdown(signum: int, frame) -> None:
    """Arrêt propre sur Ctrl+C."""
    console.print("\n[yellow]Arrêt du scheduler...[/yellow]")
    if scheduler:
        scheduler.shutdown(wait=False)
    sys.exit(0)


async def demo_scan() -> None:
    """Wrapper pour le scan avec affichage enrichi."""
    global scan_count
    scan_count += 1

    console.print(f"\n[bold blue]{'═' * 50}[/bold blue]")
    console.print(f"[bold blue]  SCAN #{scan_count} - {datetime.now().strftime('%H:%M:%S')}[/bold blue]")
    console.print(f"[bold blue]{'═' * 50}[/bold blue]\n")

    try:
        stats = await run_scan_cycle()

        # Affiche les stats
        console.print(Panel(
            f"[green]Erreurs ingérées:[/green] {stats['errors_ingested']}\n"
            f"[green]Clusters créés:[/green] {stats['errors_clustered']}\n"
            f"[green]Alertes envoyées:[/green] {stats['alerts_sent']}\n"
            f"[green]Durée:[/green] {stats['duration_seconds']:.2f}s",
            title="Résultat du scan",
            border_style="green",
        ))

    except Exception as e:
        console.print(f"[red]Erreur: {e}[/red]")


async def run_demo() -> None:
    """Lance le scheduler de démonstration."""
    global scheduler

    console.print(Panel(
        f"[cyan]Intervalle:[/cyan] {DEMO_INTERVAL_SECONDS} secondes\n"
        f"[cyan]Arrêt:[/cyan] Ctrl+C\n\n"
        f"[dim]Le scheduler va exécuter un scan immédiatement,\n"
        f"puis toutes les {DEMO_INTERVAL_SECONDS} secondes.[/dim]",
        title="[bold]Démonstration du Scheduler[/bold]",
        border_style="cyan",
    ))

    scheduler = AsyncIOScheduler()

    # Job récurrent toutes les 30 secondes
    scheduler.add_job(
        demo_scan,
        trigger=IntervalTrigger(seconds=DEMO_INTERVAL_SECONDS),
        id="demo_scan",
        name="Demo Scan",
        max_instances=1,
        coalesce=True,
    )

    # Premier scan immédiat
    console.print("\n[cyan]Exécution du scan initial...[/cyan]")
    await demo_scan()

    # Démarre le scheduler
    scheduler.start()

    next_run = scheduler.get_job("demo_scan").next_run_time
    console.print(f"\n[green]Scheduler démarré![/green]")
    console.print(f"[dim]Prochain scan: {next_run.strftime('%H:%M:%S')}[/dim]")
    console.print(f"[dim]Appuie sur Ctrl+C pour arrêter[/dim]\n")

    # Boucle infinie
    try:
        while True:
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        pass


def main() -> None:
    """Point d'entrée."""
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    try:
        asyncio.run(run_demo())
    except KeyboardInterrupt:
        console.print("[yellow]Scheduler arrêté.[/yellow]")


if __name__ == "__main__":
    main()
