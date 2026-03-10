"""
Scheduler pour l'exécution récurrente de l'agent.

POURQUOI APScheduler plutôt qu'un vrai cron ?
- Plus portable (fonctionne sur Windows, Linux, containers)
- Configuration dans le code (pas besoin de modifier crontab)
- Support natif de l'async
- Meilleure gestion des erreurs et du logging

CONCEPT CLÉ: Jobs vs Triggers
- Job: La tâche à exécuter (notre run_scan_cycle)
- Trigger: Quand l'exécuter (interval, cron expression, date précise)
"""

import asyncio
import signal
import sys

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from src.agent.main import run_scan_cycle
from src.config import get_settings

logger = structlog.get_logger(__name__)

# Variable globale pour le scheduler (permet l'arrêt propre)
scheduler: AsyncIOScheduler | None = None


def handle_shutdown(signum: int, frame) -> None:  # noqa: ANN001
    """Gère l'arrêt propre du scheduler sur SIGINT/SIGTERM.

    POURQUOI gérer les signaux ?
    - Permet un arrêt gracieux (finish current job before exit)
    - Évite la corruption de données si un job est en cours
    - Best practice pour les services long-running
    """
    logger.info("shutdown_signal_received", signal=signum)
    if scheduler:
        scheduler.shutdown(wait=False)
    sys.exit(0)


async def scheduled_scan() -> None:
    """Wrapper pour le scan qui capture les exceptions.

    POURQUOI un wrapper ?
    - APScheduler catch les exceptions mais ne les log pas bien
    - On veut garder le scheduler running même si un scan échoue
    - Permet d'ajouter de la logique de retry si nécessaire
    """
    try:
        await run_scan_cycle()
    except Exception as e:
        # Log l'erreur mais ne crash pas le scheduler
        logger.exception("scheduled_scan_failed", error=str(e))


async def run_scheduler_async() -> None:
    """Lance le scheduler async."""
    global scheduler

    settings = get_settings()

    logger.info(
        "scheduler_starting",
        interval_minutes=settings.scan_interval_minutes,
        environment=settings.environment,
    )

    # Création du scheduler async
    scheduler = AsyncIOScheduler()

    # Configuration du job récurrent
    scheduler.add_job(
        scheduled_scan,
        trigger=IntervalTrigger(minutes=settings.scan_interval_minutes),
        id="error_scan",
        name="Error Scan Job",
        # Paramètres importants:
        max_instances=1,  # Évite les exécutions parallèles si un job est lent
        coalesce=True,    # Si plusieurs exécutions sont manquées, n'en fait qu'une
        misfire_grace_time=60,  # Secondes de grâce si le job démarre en retard
    )

    # Exécute immédiatement un premier scan au démarrage
    logger.info("running_initial_scan")
    await scheduled_scan()

    # Démarre le scheduler
    scheduler.start()
    logger.info("scheduler_started", next_run=str(scheduler.get_job("error_scan").next_run_time))

    # Garde le scheduler running indéfiniment
    try:
        while True:
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        logger.info("scheduler_cancelled")


def run_scheduler() -> None:
    """Point d'entrée CLI pour le scheduler."""
    # Enregistre les handlers de signaux pour un arrêt propre
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    try:
        asyncio.run(run_scheduler_async())
    except KeyboardInterrupt:
        logger.info("scheduler_interrupted")
    finally:
        logger.info("scheduler_stopped")


if __name__ == "__main__":
    run_scheduler()
