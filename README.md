*This project has been created as part of the 42 curriculum by mvignes, maxcote, sfeijoei, dminh.*

# ft_transcendence
Real-time online chess platform: play friends or an AI, Elo ranking, chat and tournaments. Final project of the 42 Common Core.


# Backend Échecs — FastAPI (V1)

API REST de gestion de parties d'échecs développée avec **FastAPI** et **python-chess**.  
Cette **V1** utilise un stockage en mémoire (`store.py`) et sert de base validée par les tests avant la migration vers une vraie base de données.

---

## Prérequis et lancement

Conçu pour **Linux / macOS** (sous Windows, utiliser **WSL** car le `Makefile` utilise les chemins `.venv/bin/`). Il faut simplement `python3` et `make` — pas besoin d'activer le `.venv` à la main.

| Commande | Action |
| :--- | :--- |
| `make` (ou `make run`) | Crée `.venv`, installe `requirements.txt` si nécessaire et lance `uvicorn` sur `http://127.0.0.1:8000` |
| `make test` | Vérifie l'installation puis lance toute la suite `pytest -v` (133 tests) |
| `make install` | Prépare uniquement le `.venv` et installe les dépendances |
| `make freeze` | Met à jour `requirements.txt` après l'ajout d'une dépendance |
| `make clean` | Supprime `.venv`, `.pytest_cache` et les dossiers `__pycache__` |

* **Documentation interactive (Swagger)** : `http://127.0.0.1:8000/docs` (une fois le serveur lancé).
* **Tests et serveur** : `make test` utilise `TestClient` en mémoire et n'a pas besoin que `uvicorn` tourne. Si le serveur occupe déjà un terminal, ouvre un deuxième terminal pour lancer les tests.
* **Lancer un seul fichier de test** : `.venv/bin/python -m pytest -v tests/test_timeout.py`.

---

## Structure du projet

```comprehension/fastapi_lvl1
.
├── main.py                  # Point d'entrée de l'application FastAPI
├── schemas.py               # Modèles Pydantic (Game, Player, requêtes POST)
├── store.py                 # Stockage en mémoire (dicts games et players)
├── routers/
│   └── games.py             # Routes /games et logique métier de partie
├── tests/
│   ├── conftest.py          # Fixtures partagées (client, reset_store, FakeClock, helpers)
│   ├── test_games.py        # Création, lecture, /board, /winner, isolation multi-parties
│   ├── test_moves.py        # Validation UCI, coups légaux/illégaux, roques, en passant, promotion
│   ├── test_endgames.py     # Mat du lion, coup du berger, pat, manque de matériel
│   ├── test_resign.py       # Abandon en cours, en pause, nettoyage et erreurs
│   ├── test_pause_resume.py # Machine à états pause/reprise et cycles multiples
│   └── test_timeout.py      # Gestion du chrono via horloge simulée (monkeypatch)
├── Makefile                 # Automatisation venv / install / run / test
├── requirements.txt         # Dépendances figées du projet
└── .gitignore
```

---

## Ce qui est implémenté (V1)

### Routes `/games`

| Méthode & Route | Rôle | Codes principaux |
| :--- | :--- | :--- |
| `POST /games/` | Crée une partie (`initial_time` optionnel, `600.0` s par défaut) | `201`, `400`, `404`, `409`, `422` |
| `GET /games/` | Liste toutes les parties | `200` |
| `GET /games/{game_id}` | Récupère l'état complet d'une partie | `200`, `404` |
| `GET /games/{game_id}/board` | Affiche l'échiquier en texte brut (`text/plain`) | `200`, `404` |
| `GET /games/{game_id}/winner` | Renvoie le joueur vainqueur | `200`, `404`, `409` |
| `POST /games/{game_id}/move` | Joue un coup au format UCI et met à jour plateau/chrono | `200`, `400`, `403`, `404`, `409`, `422` |
| `POST /games/{game_id}/resign` | Abandonne la partie (autorisé en `ongoing` et `paused`) | `200`, `403`, `404`, `409` |
| `POST /games/{game_id}/pause` | Demande ou confirme la mise en pause (accord des 2 joueurs) | `200`, `403`, `404`, `409` |
| `POST /games/{game_id}/resume` | Demande ou confirme la reprise (accord des 2 joueurs) | `200`, `403`, `404`, `409` |

### Logique métier et propreté du code (`routers/games.py`)

* **Statuts gérés** : `ongoing`, `paused`, `checkmate`, `draw`, `resigned`, `timeout`.
* **Chronomètre (`time.monotonic()`)** :
  * Décompté indépendamment pour chaque joueur, et **uniquement après le 1er coup des Blancs** (`last_move_at` reste `None` tant que personne n'a joué).
  * La durée d'une pause n'est jamais déduite (le temps actif est sauvegardé à la confirmation de pause, et `last_move_at` est réinitialisé à la reprise seulement si la partie avait déjà démarré).
  * En cas de dépassement du temps, le chrono concerné est bloqué à `0.0`, la partie passe en `timeout` et l'adversaire gagne (`409`).
* **Pause / reprise à deux joueurs** :
  * Demande enregistrée sur `pause_requested_by` / `resume_requested_by`, double demande du même joueur refusée (`409`).
  * Jouer un coup valide annule une demande de pause en attente (contrairement à un coup invalide qui ne modifie rien).
  * La confirmation de pause vérifie le timeout avant de figer le chrono.
* **Helpers factorisés** :
  * `_get_game_for_player` centralise les contrôles `404` / `409` / `403` avec `allowed_statuses`.
  * `_check_timeout`, `_get_turn_players`, `_set_active_time` et `_finish_game` découpent proprement les règles métier.
  * `_finish_game` remet systématiquement à `None` les demandes de pause/reprise et le `current_game_id` des deux joueurs pour qu'ils puissent relancer une partie.

### Couverture de tests (133 tests au vert)

* Isolation automatique entre tests via la fixture `reset_store` (`games.clear()` / `players.clear()`).
* Aucune attente réelle (`time.sleep`) : le temps est simulé à la milliseconde grâce à `FakeClock` (`monkeypatch` sur `time.monotonic`).
* Cas vérifiés : nominal, erreurs `400`/`403`/`404`/`409`/`422`, non-mutation sur erreur, coups spéciaux (roques, prise en passant, promotion / sous-promotion), fins de partie réelles (mat du lion, coup du berger, pat, manque de matériel), abandon en cours et en pause, cycles multiples de pause/reprise et bornes exactes de timeout (y compris `clock.now == 0.0`).

---

## Limites connues V1 / Suite du projet

* **Pas de persistance** : `store.py` est en mémoire, toutes les données disparaissent au redémarrage du serveur.
* **Règles de nulle automatiques** : `board.is_game_over()` est appelé sans `claim_draw=True` ; la triple répétition et la règle des 50 coups ne terminent donc pas la partie automatiquement.
* **Ordre `409` / `403`** : dans `_get_game_for_player`, le statut (`409`) est vérifié avant l'appartenance du joueur (`403`). À inverser quand l'authentification sera en place.
* **Prochaine étape** : figer cette V1 (commit/tag) puis ouvrir une branche dédiée pour la migration vers une base de données.