import chess
import pytest

from store import games

PROMO_SETUP = ["a2a4", "b7b5", "a4b5", "e7e6", "b5b6", "g8f6", "b6b7", "h7h6"]


# Vérifie qu'un coup valide met à jour le FEN, la liste moves, last_move_at et décompte le chrono dès le coup des Noirs
def test_move_valid_updates_fen_moves_and_clock(client, make_game, clock):
	p1, p2, game = make_game(initial_time=50.0)

	resp = client.post(
		f"/games/{game['id']}/move",
		json={"player_id": p1["id"], "uci": "e2e4"},
	)
	assert resp.status_code == 200
	data = resp.json()

	expected = chess.Board()
	expected.push_uci("e2e4")
	assert data["fen"] == expected.fen()
	assert data["moves"] == ["e2e4"]
	assert data["last_move_at"] == clock.now
	assert data["time_white"] == 50.0
	assert data["time_black"] == 50.0

	clock.advance(3.5)
	resp2 = client.post(
		f"/games/{game['id']}/move",
		json={"player_id": p2["id"], "uci": "e7e5"},
	)
	assert resp2.status_code == 200
	data2 = resp2.json()
	assert data2["moves"] == ["e2e4", "e7e5"]
	assert data2["time_black"] == pytest.approx(46.5)
	assert data2["last_move_at"] == clock.now


# Vérifie qu'un coup sur une partie inexistante renvoie 404
def test_move_unknown_game_returns_404(client, make_player):
	p1 = make_player()
	resp = client.post("/games/999/move", json={"player_id": p1["id"], "uci": "e2e4"})
	assert resp.status_code == 404


# Vérifie qu'un joueur externe ou un ID inconnu est rejeté (403) sans altérer la partie
def test_move_outsider_and_unknown_player_return_403_without_mutation(client, make_game, make_player):
	_, _, game = make_game()
	outsider = make_player()
	before = client.get(f"/games/{game['id']}").json()

	for pid in (outsider["id"], 999):
		resp = client.post(f"/games/{game['id']}/move", json={"player_id": pid, "uci": "e2e4"})
		assert resp.status_code == 403
		assert client.get(f"/games/{game['id']}").json() == before


# Vérifie qu'un joueur ne peut pas jouer hors de son tour (403) — ni les Noirs au coup 1, ni les Blancs deux fois de suite
def test_move_wrong_turn_returns_403_without_mutation(client, make_game, play_moves):
	p1, p2, game = make_game()
	before1 = client.get(f"/games/{game['id']}").json()

	resp1 = client.post(f"/games/{game['id']}/move", json={"player_id": p2["id"], "uci": "e7e5"})
	assert resp1.status_code == 403
	assert client.get(f"/games/{game['id']}").json() == before1

	play_moves(game["id"], p1, p2, ["e2e4"])
	before2 = client.get(f"/games/{game['id']}").json()

	resp2 = client.post(f"/games/{game['id']}/move", json={"player_id": p1["id"], "uci": "d2d4"})
	assert resp2.status_code == 403
	assert client.get(f"/games/{game['id']}").json() == before2


# Vérifie que les formats UCI cassés et coups illégaux renvoient 400 sans rien modifier (ni chrono ni pause_requested_by)
@pytest.mark.parametrize(
	"bad_uci",
	[
		"",
		"e2",
		"zzzz",
		"e2e9",
		"e2e4e5",
		"e2e4k",
		"e7e5",  # pièce adverse
		"e3e4",  # case vide
		"e2e5",  # pion de 3 cases
		"a1a3",  # tour saute un pion
		"f1c4",  # fou saute un pion
		"d1d3",  # dame saute un pion
	],
)
def test_invalid_or_illegal_move_returns_400_without_mutation(client, make_game, clock, bad_uci):
	p1, _, game = make_game()
	client.post(f"/games/{game['id']}/pause", json={"player_id": p1["id"]})
	before = client.get(f"/games/{game['id']}").json()

	clock.advance(5.0)
	resp = client.post(f"/games/{game['id']}/move", json={"player_id": p1["id"], "uci": bad_uci})

	assert resp.status_code == 400
	assert client.get(f"/games/{game['id']}").json() == before


# Vérifie qu'ignorer un échec (laisser son roi attaqué) renvoie 400 sans modifier la partie
def test_move_leaving_king_in_check_returns_400(client, make_game, play_moves):
	p1, p2, game = make_game()
	play_moves(game["id"], p1, p2, ["e2e4", "d7d5", "f1b5"])
	before = client.get(f"/games/{game['id']}").json()

	resp = client.post(f"/games/{game['id']}/move", json={"player_id": p2["id"], "uci": "a7a6"})
	assert resp.status_code == 400
	assert client.get(f"/games/{game['id']}").json() == before


# Vérifie qu'on ne peut pas bouger une pièce clouée devant son propre roi (400)
def test_move_pinned_piece_returns_400(client, make_game, play_moves):
	p1, p2, game = make_game()
	play_moves(game["id"], p1, p2, ["e2e4", "d7d5", "f1b5", "b8c6", "g1f3"])
	before = client.get(f"/games/{game['id']}").json()

	resp = client.post(f"/games/{game['id']}/move", json={"player_id": p2["id"], "uci": "c6d4"})
	assert resp.status_code == 400
	assert client.get(f"/games/{game['id']}").json() == before


# Vérifie que le roque est refusé (400) si le roi est en échec ou traverse une case attaquée
@pytest.mark.parametrize(
	"fen,uci",
	[
		("r3k2r/8/8/8/8/8/4r3/R3K2R w KQkq - 0 1", "e1g1"),  # roi en échec
		("r3k2r/8/8/8/8/8/5r2/R3K2R w KQkq - 0 1", "e1g1"),  # petit roque passe par f1 attaqué
		("r3k2r/8/8/8/8/8/3r4/R3K2R w KQkq - 0 1", "e1c1"),  # grand roque passe par d1 attaqué
	],
)
def test_illegal_castling_returns_400(client, make_game, fen, uci):
	p1, _, game = make_game()
	games[game["id"]].fen = fen
	before = client.get(f"/games/{game['id']}").json()

	resp = client.post(f"/games/{game['id']}/move", json={"player_id": p1["id"], "uci": uci})
	assert resp.status_code == 400
	assert client.get(f"/games/{game['id']}").json() == before


# Vérifie que la prise en passant déplace bien le pion blanc en d6 et supprime le pion noir en d5
def test_en_passant_move(make_game, play_moves):
	p1, p2, game = make_game()
	after = play_moves(game["id"], p1, p2, ["e2e4", "a7a6", "e4e5", "d7d5", "e5d6"])
	board = chess.Board(after["fen"])
	assert board.piece_at(chess.D6) == chess.Piece(chess.PAWN, chess.WHITE)
	assert board.piece_at(chess.D5) is None


# Vérifie que le petit roque (e1g1) et le grand roque (e1c1) placent correctement roi et tour
def test_kingside_and_queenside_castling(make_game, play_moves):
	p1, p2, g1 = make_game()
	after_k = play_moves(g1["id"], p1, p2, ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6", "e1g1"])
	bk = chess.Board(after_k["fen"])
	assert bk.piece_at(chess.G1) == chess.Piece(chess.KING, chess.WHITE)
	assert bk.piece_at(chess.F1) == chess.Piece(chess.ROOK, chess.WHITE)

	p3, p4, g2 = make_game()
	after_q = play_moves(
		g2["id"],
		p3,
		p4,
		["d2d4", "d7d5", "b1c3", "b8c6", "c1f4", "c8f5", "d1d2", "d8d7", "e1c1"],
	)
	bq = chess.Board(after_q["fen"])
	assert bq.piece_at(chess.C1) == chess.Piece(chess.KING, chess.WHITE)
	assert bq.piece_at(chess.D1) == chess.Piece(chess.ROOK, chess.WHITE)


# Vérifie la promotion en dame (q) et la sous-promotion en cavalier (n) sur a8
@pytest.mark.parametrize(
	"promo_uci,expected_piece",
	[("b7a8q", chess.QUEEN), ("b7a8n", chess.KNIGHT)],
)
def test_promotion_and_underpromotion(make_game, play_moves, promo_uci, expected_piece):
	p1, p2, game = make_game()
	after = play_moves(game["id"], p1, p2, [*PROMO_SETUP, promo_uci])
	board = chess.Board(after["fen"])
	assert board.piece_at(chess.A8) == chess.Piece(expected_piece, chess.WHITE)


# Vérifie qu'une promotion sans préciser la pièce cible (b7a8 au lieu de b7a8q) renvoie 400
def test_promotion_without_piece_suffix_returns_400(client, make_game, play_moves):
	p1, p2, game = make_game()
	play_moves(game["id"], p1, p2, PROMO_SETUP)
	before = client.get(f"/games/{game['id']}").json()

	resp = client.post(f"/games/{game['id']}/move", json={"player_id": p1["id"], "uci": "b7a8"})
	assert resp.status_code == 400
	assert client.get(f"/games/{game['id']}").json() == before


# Vérifie qu'on ne peut jouer aucun coup (409) dans tous les statuts autres que "ongoing"
@pytest.mark.parametrize(
	"status_kind",
	["paused", "resigned", "checkmate", "draw", "timeout"],
)
def test_move_on_non_ongoing_game_returns_409(client, make_game, play_moves, clock, status_kind):
	p1, p2, game = make_game(initial_time=5.0)
	gid = game["id"]

	if status_kind == "paused":
		client.post(f"/games/{gid}/pause", json={"player_id": p1["id"]})
		client.post(f"/games/{gid}/pause", json={"player_id": p2["id"]})
		actor = p1
	elif status_kind == "resigned":
		client.post(f"/games/{gid}/resign", json={"player_id": p1["id"]})
		actor = p1
	elif status_kind == "checkmate":
		play_moves(gid, p1, p2, ["f2f3", "e7e5", "g2g4", "d8h4"])
		actor = p1
	elif status_kind == "draw":
		games[gid].fen = "4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"
		play_moves(gid, p1, p2, ["e1e2"])
		actor = p2
	else:
		play_moves(gid, p1, p2, ["e2e4"])
		clock.advance(10.0)
		client.post(f"/games/{gid}/move", json={"player_id": p2["id"], "uci": "e7e5"})
		actor = p2

	before = client.get(f"/games/{gid}").json()
	resp = client.post(f"/games/{gid}/move", json={"player_id": actor["id"], "uci": "e2e4"})
	assert resp.status_code == 409
	assert client.get(f"/games/{gid}").json() == before


# Vérifie que les payloads JSON incomplets ou mal typés pour un coup renvoient 422
@pytest.mark.parametrize(
	"payload",
	[
		{},
		{"player_id": 1},
		{"uci": "e2e4"},
		{"player_id": "abc", "uci": "e2e4"},
		{"player_id": 1, "uci": 123},
	],
)
def test_move_invalid_payload_returns_422(client, make_game, payload):
	_, _, game = make_game()
	assert client.post(f"/games/{game['id']}/move", json=payload).status_code == 422