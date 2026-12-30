import time

import pytest
from fastapi.testclient import TestClient

from main import app
from store import games, players


# Fausse horloge contrôlée manuellement pour simuler l'écoulement du temps sans time.sleep
class FakeClock:
	# Initialise l'horloge à un timestamp de départ arbitraire (1000.0 par défaut)
	def __init__(self, start: float = 1000.0):
		self.now = start

	# Renvoie l'heure actuelle simulée quand time.monotonic() est appelé par le code
	def __call__(self) -> float:
		return self.now

	# Fait avancer l'horloge simulée de N secondes instantanément
	def advance(self, seconds: float) -> None:
		self.now += seconds


# Vide le store en mémoire avant chaque test pour que les tests restent 100 % isolés
@pytest.fixture(autouse=True)
def reset_store():
	games.clear()
	players.clear()


# Fournit un client HTTP de test branché directement sur l'app FastAPI (sans lancer uvicorn)
@pytest.fixture
def client():
	return TestClient(app)


# Remplace time.monotonic par notre FakeClock pendant toute la durée du test
@pytest.fixture
def clock(monkeypatch):
	fake = FakeClock()
	monkeypatch.setattr(time, "monotonic", fake)
	return fake


# Fournit un helper pour créer des joueurs à la volée avec un pseudo unique automatique
@pytest.fixture
def make_player(client):
	counter = {"n": 0}

	# Crée un joueur via POST /players/ (adapte l'URL et la clé "username" si besoin)
	def _create(username: str | None = None):
		counter["n"] += 1
		name = username or f"player_{counter['n']}"
		resp = client.post("/players/", json={"username": name})
		assert resp.status_code in (200, 201), resp.text
		return resp.json()

	return _create


# Fournit un helper pour créer une partie (avec 2 nouveaux joueurs si non précisés)
@pytest.fixture
def make_game(client, make_player):
	# Envoie POST /games/ et vérifie que la partie est bien créée (201)
	def _create(initial_time: float | None = None, white=None, black=None):
		p1 = white or make_player()
		p2 = black or make_player()
		payload = {"white_player_id": p1["id"], "black_player_id": p2["id"]}
		if initial_time is not None:
			payload["initial_time"] = initial_time
		resp = client.post("/games/", json=payload)
		assert resp.status_code == 201, resp.text
		return p1, p2, resp.json()

	return _create


# Fournit un helper pour enchaîner rapidement une liste de coups alternés Blanc / Noir
@pytest.fixture
def play_moves(client):
	# Joue chaque coup UCI tour à tour et vérifie que chacun renvoie 200
	def _play(game_id: int, p1: dict, p2: dict, ucis: list[str]):
		resp = None
		for idx, uci in enumerate(ucis):
			player = p1 if idx % 2 == 0 else p2
			resp = client.post(
				f"/games/{game_id}/move",
				json={"player_id": player["id"], "uci": uci},
			)
			assert resp.status_code == 200, f"Coup {idx + 1} ({uci}) échoué: {resp.text}"
		return resp.json() if resp is not None else client.get(f"/games/{game_id}").json()

	return _play