import pytest

from store import games


# Vérifie la boucle complète pause -> reprise dans les deux sens (Blanc initie ou Noir initie)
@pytest.mark.parametrize("first_idx", [0, 1])
def test_pause_and_resume_symmetry(client, make_game, first_idx):
	p1, p2, game = make_game()
	pair = (p1, p2)
	first, second = pair[first_idx], pair[1 - first_idx]
	gid = game["id"]

	r1 = client.post(f"/games/{gid}/pause", json={"player_id": first["id"]})
	assert r1.status_code == 200
	assert r1.json()["status"] == "ongoing"
	assert r1.json()["pause_requested_by"] == first["id"]

	r2 = client.post(f"/games/{gid}/pause", json={"player_id": second["id"]})
	assert r2.status_code == 200
	assert r2.json()["status"] == "paused"
	assert r2.json()["pause_requested_by"] is None

	r3 = client.post(f"/games/{gid}/resume", json={"player_id": second["id"]})
	assert r3.status_code == 200
	assert r3.json()["status"] == "paused"
	assert r3.json()["resume_requested_by"] == second["id"]

	r4 = client.post(f"/games/{gid}/resume", json={"player_id": first["id"]})
	assert r4.status_code == 200
	assert r4.json()["status"] == "ongoing"
	assert r4.json()["resume_requested_by"] is None


# Vérifie qu'un même joueur ne peut pas valider sa propre demande de pause ou de reprise (409)
def test_double_pause_and_double_resume_request_return_409(client, make_game):
	p1, p2, game = make_game()
	gid = game["id"]

	client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
	before_pause = client.get(f"/games/{gid}").json()
	dup_pause = client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
	assert dup_pause.status_code == 409
	assert client.get(f"/games/{gid}").json() == before_pause

	client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]})
	client.post(f"/games/{gid}/resume", json={"player_id": p2["id"]})
	before_resume = client.get(f"/games/{gid}").json()
	dup_resume = client.post(f"/games/{gid}/resume", json={"player_id": p2["id"]})
	assert dup_resume.status_code == 409
	assert client.get(f"/games/{gid}").json() == before_resume


# Vérifie les erreurs 404, 403 (intrus/inconnu) et 409 (resume en cours, pause déjà en pause)
def test_pause_resume_errors_404_403_and_wrong_status_409(client, make_game, make_player):
	p1, p2, game = make_game()
	outsider = make_player()
	gid = game["id"]

	# 404 sur partie inexistante
	assert client.post("/games/999/pause", json={"player_id": p1["id"]}).status_code == 404
	assert client.post("/games/999/resume", json={"player_id": p1["id"]}).status_code == 404

	# Sur partie ongoing : /pause vérifie le joueur (403), /resume rejette d'abord le statut (409)
	assert client.post(f"/games/{gid}/pause", json={"player_id": outsider["id"]}).status_code == 403
	assert client.post(f"/games/{gid}/pause", json={"player_id": 999}).status_code == 403
	assert client.post(f"/games/{gid}/resume", json={"player_id": p1["id"]}).status_code == 409
	assert client.post(f"/games/{gid}/resume", json={"player_id": outsider["id"]}).status_code == 409

	# Mise en pause : /pause rejette le statut (409), /resume vérifie le joueur (403)
	client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
	client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]})
	assert client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]}).status_code == 409
	assert client.post(f"/games/{gid}/resume", json={"player_id": outsider["id"]}).status_code == 403
	assert client.post(f"/games/{gid}/resume", json={"player_id": 999}).status_code == 403



# Vérifie que /pause et /resume renvoient 409 sur toute partie déjà terminée
@pytest.mark.parametrize("finish_kind", ["resigned", "checkmate", "draw", "timeout"])
def test_pause_and_resume_on_finished_game_return_409(client, make_game, play_moves, clock, finish_kind):
	p1, p2, game = make_game(initial_time=5.0)
	gid = game["id"]

	if finish_kind == "resigned":
		client.post(f"/games/{gid}/resign", json={"player_id": p1["id"]})
	elif finish_kind == "checkmate":
		play_moves(gid, p1, p2, ["f2f3", "e7e5", "g2g4", "d8h4"])
	elif finish_kind == "draw":
		games[gid].fen = "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"
		play_moves(gid, p1, p2, ["e1e2"])
	else:
		play_moves(gid, p1, p2, ["e2e4"])
		clock.advance(10.0)
		client.post(f"/games/{gid}/move", json={"player_id": p2["id"], "uci": "e7e5"})

	assert client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]}).status_code == 409
	assert client.post(f"/games/{gid}/resume", json={"player_id": p1["id"]}).status_code == 409


# Vérifie qu'une pause + reprise avant le 1er coup laisse last_move_at à None et ne démarre pas le chrono
def test_pause_before_first_move_keeps_last_move_at_none(client, make_game, clock):
	p1, p2, game = make_game(initial_time=100.0)
	gid = game["id"]

	clock.advance(500.0)
	client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
	paused = client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]}).json()
	assert paused["status"] == "paused"
	assert paused["last_move_at"] is None
	assert paused["time_white"] == 100.0

	clock.advance(5000.0)
	client.post(f"/games/{gid}/resume", json={"player_id": p1["id"]})
	resumed = client.post(f"/games/{gid}/resume", json={"player_id": p2["id"]}).json()
	assert resumed["status"] == "ongoing"
	assert resumed["last_move_at"] is None

	clock.advance(500.0)
	move = client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "e2e4"}).json()
	assert move["time_white"] == 100.0
	assert move["last_move_at"] == clock.now


# Vérifie qu'un coup valide annule la demande de pause en cours, contrairement à un coup illégal (400)
def test_valid_move_cancels_pause_request_but_invalid_move_does_not(client, make_game):
	p1, p2, game = make_game()
	gid = game["id"]

	# p2 demande la pause pendant que c'est le tour de p1
	client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]})

	# Coup illégal -> la demande reste active
	bad = client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "e2e5"})
	assert bad.status_code == 400
	assert client.get(f"/games/{gid}").json()["pause_requested_by"] == p2["id"]

	# Coup valide -> la demande est annulée
	good = client.post(f"/games/{gid}/move", json={"player_id": p1["id"], "uci": "e2e4"})
	assert good.status_code == 200
	assert good.json()["pause_requested_by"] is None

	# Une nouvelle demande de p1 ne met PAS immédiatement en pause
	re_req = client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
	assert re_req.status_code == 200
	assert re_req.json()["status"] == "ongoing"
	assert re_req.json()["pause_requested_by"] == p1["id"]


# Vérifie sur 2 pauses très longues successives que seul le temps actif de réflexion est décompté
def test_multiple_pause_cycles_do_not_drain_clock(client, make_game, play_moves, clock):
	p1, p2, game = make_game(initial_time=100.0)
	gid = game["id"]

	play_moves(gid, p1, p2, ["e2e4"])

	# Cycle 1 : Noir réfléchit 30s, puis pause de 99 999s
	clock.advance(30.0)
	client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
	p_data = client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]}).json()
	assert p_data["time_black"] == pytest.approx(70.0)

	clock.advance(99999.0)
	client.post(f"/games/{gid}/resume", json={"player_id": p1["id"]})
	client.post(f"/games/{gid}/resume", json={"player_id": p2["id"]})

	# Cycle 2 : Noir réfléchit encore 10s, puis pause de 5000s
	clock.advance(10.0)
	client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]})
	p_data2 = client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]}).json()
	assert p_data2["time_black"] == pytest.approx(60.0)

	clock.advance(5000.0)
	client.post(f"/games/{gid}/resume", json={"player_id": p2["id"]})
	client.post(f"/games/{gid}/resume", json={"player_id": p1["id"]})

	# Noir réfléchit 5s puis joue
	clock.advance(5.0)
	after = client.post(f"/games/{gid}/move", json={"player_id": p2["id"], "uci": "e7e5"}).json()
	assert after["time_black"] == pytest.approx(55.0)
	assert after["time_white"] == 100.0