"""
Error Sentinel - Agent de surveillance des erreurs automatisé.

Ce package contient les modules principaux de l'agent:
- agent/     : Moteur principal et orchestration
- ingestion/ : Connexion aux sources de logs (Sentry, Azure)
- clustering/: Regroupement sémantique des erreurs
- context/   : Intégration Airweave pour la récupération de contexte
- alerting/  : Envoi des alertes Slack enrichies
- config/    : Configuration centralisée
"""

__version__ = "0.1.0"
