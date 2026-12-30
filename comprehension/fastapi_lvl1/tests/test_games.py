import chess
import pytest

from store import games, players


# Vérifie l'état initial complet d'une partie créée avec le chrono par défaut (600s)
def test_create_game_default_time_and_initial_state(make_game):
	p1, p2, game = make_game()

	assert game["white_player_id"] == p1["id"]
	assert game["black_player_id"] == p2["id"]
	assert game["status"] == "ongoing"
	assert game["winner_id"] is None
	assert game["moves"] == []
	assert game["fen"] == chess.STARTING_FEN
	assert game["time_white"] == 600.0
	assert game["time_black"] == 600.0
	assert game["last_move_at"] is None
	assert game["pause_requested_by"] is None
	assert game["resume_requested_by"] is None
	assert players[p1["id"]].current_game_id == game["id"]
	assert players[p2["id"]].current_game_id == game["id"]


# Vérifie que initial_time est bien appliqué aux deux joueurs pour différentes durées
@pytest.mark.parametrize("custom_time", [120.0, 0.01, 3600.0])
def test_create_game_custom_time(make_game, custom_time):
	_, _, game = make_game(initial_time=custom_time)
	assert game["time_white"] == custom_time
	assert game["time_black"] == custom_time


# Vérifie qu'un ou deux joueurs inexistants renvoient 404 sans créer de partie fantôme
@pytest.mark.parametrize(
	"white_missing,black_missing",
	[(True, False), (False, True), (True, True)],
)
def test_create_game_unknown_player_returns_404(client, make_player, white_missing, black_missing):
	p1 = make_player()
	p2 = make_player()
	white_id = 999 if white_missing else p1["id"]
	black_id = 888 if black_missing else p2["id"]

	resp = client.post("/games/", json={"white_player_id": white_id, "black_player_id": black_id})
	assert resp.status_code == 404
	assert client.get("/games/").json() == []
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None


# Vérifie qu'un joueur ne peut pas jouer contre lui-même (400) et que rien n'est modifié
def test_create_game_same_player_returns_400_without_mutation(client, make_player):
	p1 = make_player()
	resp = client.post("/games/", json={"white_player_id": p1["id"], "black_player_id": p1["id"]})

	assert resp.status_code == 400
	assert client.get("/games/").json() == []
	assert players[p1["id"]].current_game_id is None


# Vérifie qu'un joueur déjà en partie (blanc, noir ou les deux) ne peut pas en rejoindre une autre (409)
@pytest.mark.parametrize("busy_side", ["white", "black", "both"])
def test_create_game_player_already_in_game_returns_409(client, make_player, make_game, busy_side):
	p1, p2, existing = make_game()
	p3 = make_player()
	p4 = make_player()

	if busy_side == "white":
		payload = {"white_player_id": p1["id"], "black_player_id": p3["id"]}
	elif busy_side == "black":
		payload = {"white_player_id": p3["id"], "black_player_id": p2["id"]}
	else:
		payload = {"white_player_id": p1["id"], "black_player_id": p2["id"]}

	resp = client.post("/games/", json=payload)
	assert resp.status_code == 409
	assert len(client.get("/games/").json()) == 1
	assert players[p1["id"]].current_game_id == existing["id"]
	assert players[p2["id"]].current_game_id == existing["id"]
	assert players[p3["id"]].current_game_id is None
	assert players[p4["id"]].current_game_id is None


# Vérifie que Pydantic rejette (422) un initial_time nul, négatif ou non numérique
@pytest.mark.parametrize("bad_time", [0, 0.0, -1, -0.001, "abc"])
def test_create_game_invalid_initial_time_returns_422(client, make_player, bad_time):
	p1 = make_player()
	p2 = make_player()
	resp = client.post(
		"/games/",
		json={"white_player_id": p1["id"], "black_player_id": p2["id"], "initial_time": bad_time},
	)
	assert resp.status_code == 422


# Vérifie que les payloads JSON incomplets ou mal typés à la création renvoient 422
@pytest.mark.parametrize(
	"payload",
	[
		{},
		{"white_player_id": 1},
		{"black_player_id": 2},
		{"white_player_id": "abc", "black_player_id": 2},
	],
)
def test_create_game_invalid_payload_returns_422(client, payload):
	assert client.post("/games/", json=payload).status_code == 422


# Vérifie que GET /games/ renvoie [] au départ puis liste toutes les parties (en cours et finies)
def test_list_games_empty_then_multiple(client, make_game):
	assert client.get("/games/").json() == []

	_, _, g1 = make_game()
	p3, _, g2 = make_game()
	client.post(f"/games/{g2['id']}/resign", json={"player_id": p3["id"]})

	all_games = client.get("/games/").json()
	assert len(all_games) == 2
	assert {g["id"] for g in all_games} == {g1["id"], g2["id"]}
	assert {g["status"] for g in all_games} == {"ongoing", "resigned"}


# Vérifie que GET /games/{id} renvoie 404 pour un ID inexistant, nul ou négatif
@pytest.mark.parametrize("game_id", [999, 0, -1])
def test_get_game_not_found_returns_404(client, game_id):
	assert client.get(f"/games/{game_id}").status_code == 404


# Vérifie que GET /games/{id} renvoie 422 si l'ID dans l'URL n'est pas un entier
def test_get_game_invalid_id_type_returns_422(client):
	assert client.get("/games/abc").status_code == 422


# Vérifie GET /games/{id}/board (404 si inconnue, text/plain initial, puis mis à jour après e2e4)
def test_get_board_start_and_after_move(client, make_game, play_moves):
	assert client.get("/games/999/board").status_code == 404

	p1, p2, game = make_game()
	resp = client.get(f"/games/{game['id']}/board")
	assert resp.status_code == 200
	assert "text/plain" in resp.headers["content-type"]
	assert resp.text == str(chess.Board())

	play_moves(game["id"], p1, p2, ["e2e4"])
	expected = chess.Board()
	expected.push_uci("e2e4")

	resp_after = client.get(f"/games/{game['id']}/board")
	assert resp_after.status_code == 200
	assert resp_after.text == str(expected)


# Vérifie que GET /winner renvoie 404 (inconnue) ou 409 tant qu'il n'y a pas de gagnant (en cours, pause, nulle)
def test_get_winner_errors_and_draw(client, make_game, play_moves):
	assert client.get("/games/999/winner").status_code == 404

	p1, p2, game = make_game()
	# Partie en cours
	assert client.get(f"/games/{game['id']}/winner").status_code == 409

	# Partie en pause
	client.post(f"/games/{game['id']}/pause", json={"player_id": p1["id"]})
	client.post(f"/games/{game['id']}/pause", json={"player_id": p2["id"]})
	assert client.get(f"/games/{game['id']}/winner").status_code == 409

	# Reprise puis nulle (manque de matériel : roi contre roi)
	client.post(f"/games/{game['id']}/resume", json={"player_id": p1["id"]})
	client.post(f"/games/{game['id']}/resume", json={"player_id": p2["id"]})
	games[game["id"]].fen = "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"
	draw_game = play_moves(game["id"], p1, p2, ["e1e2"])
	assert draw_game["status"] == "draw"
	assert client.get(f"/games/{game['id']}/winner").status_code == 409


# Vérifie que jouer ou abandonner dans une partie ne touche absolument pas une autre partie en parallèle
def test_parallel_games_are_isolated(client, make_game, play_moves):
	p1, p2, g1 = make_game(initial_time=100.0)
	p3, p4, g2 = make_game(initial_time=200.0)
	g2_before = client.get(f"/games/{g2['id']}").json()

	play_moves(g1["id"], p1, p2, ["e2e4", "e7e5"])
	client.post(f"/games/{g1['id']}/resign", json={"player_id": p1["id"]})

	assert client.get(f"/games/{g2['id']}").json() == g2_before
	assert players[p3["id"]].current_game_id == g2["id"]
	assert players[p4["id"]].current_game_id == g2["id"]


# Vérifie que deux joueurs peuvent relancer une revanche (couleurs inversées) dès la fin d'une partie
def test_players_can_rematch_with_swapped_colors_after_finish(client, make_game):
	p1, p2, g1 = make_game()
	client.post(f"/games/{g1['id']}/resign", json={"player_id": p1["id"]})

	_, _, g2 = make_game(white=p2, black=p1)
	assert g2["id"] != g1["id"]
	assert g2["status"] == "ongoing"
	assert players[p1["id"]].current_game_id == g2["id"]
	assert players[p2["id"]].current_game_id == g2["id"]