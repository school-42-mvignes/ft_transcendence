import pytest

from store import players


# Vérifie qu'aucun timeout ne peut survenir avant que le 1er coup des Blancs ne soit joué
def test_no_timeout_before_first_move(client, make_game, clock):
	p1, _, game = make_game(initial_time=10.0)
	clock.advance(99999.0)

	resp = client.post(f"/games/{game['id']}/move", json={"player_id": p1["id"], "uci": "e2e4"})
	assert resp.status_code == 200
	assert resp.json()["time_white"] == 10.0
	assert resp.json()["last_move_at"] == clock.now


# Vérifie qu'un coup joué 1 milliseconde avant la limite réussit encore et laisse exactement 0.001s
def test_just_before_timeout_succeeds(client, make_game, play_moves, clock):
	p1, p2, game = make_game(initial_time=10.0)
	play_moves(game["id"], p1, p2, ["e2e4"])

	clock.advance(9.999)
	resp = client.post(f"/games/{game['id']}/move", json={"player_id": p2["id"], "uci": "e7e5"})
	assert resp.status_code == 200
	assert resp.json()["time_black"] == pytest.approx(0.001)


# Vérifie le timeout des Noirs à la borne exacte (10.0s) et très au-delà (50.0s) : 409, temps bloqué à 0.0 et Blanc gagne
@pytest.mark.parametrize("elapsed", [10.0, 50.0])
def test_black_timeout_at_exact_boundary_and_after(client, make_game, play_moves, clock, elapsed):
	p1, p2, game = make_game(initial_time=10.0)
	gid = game["id"]
	play_moves(gid, p1, p2, ["e2e4"])

	clock.advance(elapsed)
	resp = client.post(f"/games/{gid}/move", json={"player_id": p2["id"], "uci": "e7e5"})
	assert resp.status_code == 409

	after = client.get(f"/games/{gid}").json()
	assert after["status"] == "timeout"
	assert after["time_black"] == 0.0  # jamais négatif
	assert after["winner_id"] == p1["id"]
	assert after["pause_requested_by"] is None
	assert after["resume_requested_by"] is None
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None
	assert client.get(f"/games/{gid}/winner").json()["id"] == p1["id"]


# Vérifie le timeout côté Blancs : 409, time_white à 0.0, time_black intact et Noir gagne
def test_white_timeout_gives_win_to_black(client, make_game, play_moves, clock):
	p1, p2, game = make_game(initial_time=10.0)
	gid = game["id"]
	play_moves(gid, p1, p2, ["e2e4", "e7e5"])

	clock.advance(10.0)
	resp = client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "g1f3"})
	assert resp.status_code == 409

	after = client.get(f"/games/{gid}").json()
	assert after["status"] == "timeout"
	assert after["time_white"] == 0.0
	assert after["time_black"] == 10.0
	assert after["winner_id"] == p2["id"]
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None


# Vérifie que le décompte des deux chronos se cumule indépendamment sur plusieurs coups d'affilée
def test_cumulative_time_across_multiple_moves(client, make_game, clock):
	p1, p2, game = make_game(initial_time=10.0)
	gid = game["id"]

	# Coup 1 Blanc (le chrono démarre seulement après)
	assert client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "e2e4"}).status_code == 200

	clock.advance(2.5)
	r = client.post(f"/games/{gid}/move", json={"player_id": p2["id"], "uci": "e7e5"})
	assert r.json()["time_black"] == pytest.approx(7.5)

	clock.advance(3.0)
	r = client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "g1f3"})
	assert r.json()["time_white"] == pytest.approx(7.0)

	clock.advance(1.5)
	r = client.post(f"/games/{gid}/move", json={"player_id": p2["id"], "uci": "b8c6"})
	assert r.json()["time_black"] == pytest.approx(6.0)

	clock.advance(4.25)
	r = client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "f1c4"})
	assert r.json()["time_white"] == pytest.approx(2.75)


# Vérifie le cas piège où time.monotonic() vaut 0.0 (protège contre un test `if game.last_move_at:` au lieu de `is not None`)
def test_clock_value_zero_is_handled_properly(client, make_game, clock):
	p1, p2, game = make_game(initial_time=10.0)
	gid = game["id"]
	clock.now = 0.0

	r1 = client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "e2e4"})
	assert r1.json()["last_move_at"] == 0.0

	clock.advance(3.0)
	r2 = client.post(f"/games/{gid}/move", json={"player_id": p2["id"], "uci": "e7e5"})
	assert r2.json()["time_black"] == pytest.approx(7.0)


# Vérifie que confirmer une pause après dépassement du temps déclenche un timeout (409) au lieu de mettre en pause
def test_confirming_pause_after_timeout_triggers_timeout_not_pause(client, make_game, play_moves, clock):
	p1, p2, game = make_game(initial_time=10.0)
	gid = game["id"]
	play_moves(gid, p1, p2, ["e2e4"])

	client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
	clock.advance(10.0)

	resp = client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]})
	assert resp.status_code == 409

	after = client.get(f"/games/{gid}").json()
	assert after["status"] == "timeout"
	assert after["winner_id"] == p1["id"]
	assert after["time_black"] == 0.0
	assert after["pause_requested_by"] is None
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None


# Vérifie qu'envoyer un coup UCI invalide après expiration du temps renvoie bien 409 (timeout) et non 400
def test_invalid_uci_after_timeout_triggers_timeout_409_not_400(client, make_game, play_moves, clock):
	p1, p2, game = make_game(initial_time=10.0)
	gid = game["id"]
	play_moves(gid, p1, p2, ["e2e4"])

	clock.advance(10.0)
	resp = client.post(f"/games/{gid}/move", json={"player_id": p2["id"], "uci": "zzzz"})
	assert resp.status_code == 409
	assert client.get(f"/games/{gid}").json()["status"] == "timeout"


# Vérifie que si le mauvais joueur envoie un coup après dépassement du temps de son adversaire, on renvoie 403 sans clore la partie
def test_wrong_turn_after_timeout_returns_403_without_finishing(client, make_game, play_moves, clock):
	p1, p2, game = make_game(initial_time=10.0)
	gid = game["id"]
	play_moves(gid, p1, p2, ["e2e4"])  # tour des Noirs

	clock.advance(10.0)
	resp = client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "d2d4"})
	assert resp.status_code == 403
	assert client.get(f"/games/{gid}").json()["status"] == "ongoing"