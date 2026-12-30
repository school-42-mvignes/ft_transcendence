import pytest

from store import games, players


# Vérifie que Blanc ou Noir peut abandonner avant même le 1er coup, désignant l'adversaire vainqueur et libérant les joueurs
@pytest.mark.parametrize("resigner_idx", [0, 1])
def test_resign_before_first_move_sets_opponent_as_winner(client, make_game, resigner_idx):
	p1, p2, game = make_game()
	players_pair = (p1, p2)
	resigner = players_pair[resigner_idx]
	expected_winner = players_pair[1 - resigner_idx]

	resp = client.post(f"/games/{game['id']}/resign", json={"player_id": resigner["id"]})
	assert resp.status_code == 200
	data = resp.json()

	assert data["status"] == "resigned"
	assert data["winner_id"] == expected_winner["id"]
	assert data["pause_requested_by"] is None
	assert data["resume_requested_by"] is None
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None
	assert client.get(f"/games/{game['id']}/winner").json()["id"] == expected_winner["id"]


# Vérifie qu'un joueur peut abandonner même pendant le tour de son adversaire
def test_resign_is_allowed_out_of_turn(client, make_game, play_moves):
	p1, p2, game = make_game()
	play_moves(game["id"], p1, p2, ["e2e4"])  # tour des Noirs

	resp = client.post(f"/games/{game['id']}/resign", json={"player_id": p1["id"]})
	assert resp.status_code == 200
	assert resp.json()["winner_id"] == p2["id"]


# Vérifie que l'abandon remet à None une demande de pause en attente
def test_resign_clears_pending_pause_request(client, make_game):
	p1, p2, game = make_game()
	client.post(f"/games/{game['id']}/pause", json={"player_id": p1["id"]})

	resp = client.post(f"/games/{game['id']}/resign", json={"player_id": p2["id"]})
	assert resp.status_code == 200
	data = resp.json()
	assert data["status"] == "resigned"
	assert data["winner_id"] == p1["id"]
	assert data["pause_requested_by"] is None


# Vérifie qu'on peut abandonner pendant une pause (avec ou sans demande de reprise) et que tout est nettoyé
@pytest.mark.parametrize("with_resume_request", [False, True])
def test_resign_while_paused_works_and_cleans_requests(client, make_game, with_resume_request):
	p1, p2, game = make_game()
	gid = game["id"]
	client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
	client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]})

	if with_resume_request:
		client.post(f"/games/{gid}/resume", json={"player_id": p1["id"]})

	resp = client.post(f"/games/{gid}/resign", json={"player_id": p1["id"]})
	assert resp.status_code == 200
	data = resp.json()
	assert data["status"] == "resigned"
	assert data["winner_id"] == p2["id"]
	assert data["pause_requested_by"] is None
	assert data["resume_requested_by"] is None
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None


# Vérifie les erreurs 404 (partie inconnue) et 403 (joueur externe ou inconnu) sans mutation
def test_resign_errors_404_and_403(client, make_game, make_player):
	_, _, game = make_game()
	outsider = make_player()
	before = client.get(f"/games/{game['id']}").json()

	assert client.post("/games/999/resign", json={"player_id": outsider["id"]}).status_code == 404
	assert client.post(f"/games/{game['id']}/resign", json={"player_id": outsider["id"]}).status_code == 403
	assert client.post(f"/games/{game['id']}/resign", json={"player_id": 999}).status_code == 403
	assert client.get(f"/games/{game['id']}").json() == before


# Vérifie qu'on ne peut pas abandonner une partie déjà terminée (409), quel que soit son motif de fin
@pytest.mark.parametrize("finish_kind", ["resigned", "checkmate", "draw", "timeout"])
def test_resign_on_finished_game_returns_409(client, make_game, play_moves, clock, finish_kind):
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

	before = client.get(f"/games/{gid}").json()
	resp = client.post(f"/games/{gid}/resign", json={"player_id": p2["id"]})
	assert resp.status_code == 409
	assert client.get(f"/games/{gid}").json() == before