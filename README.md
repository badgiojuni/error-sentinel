# Error Sentinel

Agent de surveillance des erreurs automatisé qui scanne les logs de production, trouve la cause racine et envoie des alertes Slack enrichies.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      Error Sentinel Agent                        │
├─────────────────────────────────────────────────────────────────┤
│  1. INGESTION     → Récupère les erreurs brutes (Sentry/Azure)  │
│  2. CLUSTERING    → Regroupe par cause racine (embeddings)      │
│  3. CONTEXT       → Enrichit via Airweave (code, tickets, docs) │
│  4. SEVERITY      → Détermine la sévérité (S1-S4)               │
│  5. ALERTING      → Envoie l'alerte Slack enrichie              │
└─────────────────────────────────────────────────────────────────┘
```

## Stack Technique

- **Python 3.11+** - Langage principal
- **Airweave** - Couche de récupération de contexte sémantique
- **Sentence Transformers** - Embeddings pour le clustering
- **APScheduler** - Planification des tâches
- **Slack SDK** - Envoi des alertes

## Installation

### Prérequis

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) (recommandé) ou pip

### Setup

```bash
# Cloner et se positionner dans le projet
cd error-sentinel

# Créer l'environnement virtuel et installer les dépendances
uv venv
source .venv/bin/activate  # Linux/Mac
# ou: .venv\Scripts\activate  # Windows

uv pip install -e ".[dev]"

# Copier et configurer les variables d'environnement
cp .env.example .env
# Éditer .env avec vos credentials
```

### Lancer Airweave (Docker)

```bash
git clone https://github.com/airweave-ai/airweave.git ../airweave-server
cd ../airweave-server
./start.sh
# Accessible sur http://localhost:8080
```

## Utilisation

### Exécution unique

```bash
# Lance un seul cycle de scan
error-sentinel
```

### Mode Scheduler (Production)

```bash
# Lance le scheduler qui exécute le scan toutes les X minutes
sentinel-cron
```

### Docker (à venir)

```bash
docker-compose up -d
```

## Structure du Projet

```
error-sentinel/
├── src/
│   ├── agent/           # Moteur principal et scheduler
│   ├── ingestion/       # Connexion Sentry/Azure
│   ├── clustering/      # Clustering sémantique
│   ├── context/         # Intégration Airweave
│   ├── alerting/        # Alertes Slack
│   └── config/          # Configuration Pydantic
├── tests/
│   ├── unit/
│   └── integration/
├── scripts/
└── docs/
```

## Roadmap

- [x] Phase 1.1: Structure du projet
- [ ] Phase 1.2: Ingestion des logs (Sentry)
- [ ] Phase 1.3: Scheduler de base
- [ ] Phase 2.1: Clustering sémantique
- [ ] Phase 2.2: Intégration Airweave
- [ ] Phase 2.3: Recherche historique Slack
- [ ] Phase 3.1: Logique de sévérité
- [ ] Phase 3.2: Alertes Slack enrichies
- [ ] Phase 3.3: Tests et optimisation

## Développement

```bash
# Lancer les tests
pytest

# Lancer le linter
ruff check src/

# Formatter le code
ruff format src/

# Type checking
mypy src/
```

## Licence

MIT
