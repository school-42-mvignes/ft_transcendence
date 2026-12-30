import chess
import pytest

from store import players  # passe en "from app.store import players" si l'étape 1 (backend/app/) est déjà faite

FOOLS_MATE_4_PLIES = ["f2f3", "e7e5", "g2g4", "d8h4"]

SCHOLARS_MATE_7_PLIES = [
	"e2e4", "e7e5",
	"d1h5", "b8c6",
	"f1c4", "g8f6",
	"h5f7",
]

STALEMATE_19_PLIES = [
	"e2e3", "a7a5", "d1h5", "a8a6", "h5a5", "h7h5", "h2h4", "a6h6", "a5c7", "f7f6",
	"c7d7", "e8f7", "d7b7", "d8d3", "b7b8", "d3h7", "b8c8", "f7g6", "c8e6",
]

# Vraie partie légale de 32 coups menant exactement à Kd1 contre kf4 (matériel insuffisant)
KING_VS_KING_64_PLIES = [
	"e2e4", "d7d5",
	"e4d5", "e7e5",
	"d5e6", "c8e6",
	"d2d4", "c7c5",
	"d4c5", "d8d1",
	"e1d1", "e6c4",
	"f1c4", "f8c5",
	"c1e3", "c5e3",
	"f2e3", "g8f6",
	"c4f7", "e8f7",
	"b1c3", "b8c6",
	"g1f3", "h8d8",
	"d1e2", "d8d2",
	"e2d2", "a8d8",
	"d2e2", "f6d5",
	"c3d5", "d8d5",
	"a1d1", "d5d1",
	"e2d1", "c6b4",
	"h1f1", "b4a2",
	"f3e5", "f7e6",
	"f1f7", "e6e5",
	"f7g7", "e5e4",
	"g7h7", "e4e3",
	"h7b7", "a2b4",
	"b7a7", "b4c2",
	"b2b4", "c2b4",
	"g2g4", "e3f4",
	"h2h4", "f4g4",
	"a7a5", "g4h4",
	"a5b5", "h4g4",
	"b5b4", "g4f5",
	"b4f4", "f5f4",
]

# Vérifie le mat du berger (victoire des Blancs), /winner, le nettoyage des états et le blocage post-fin
def test_scholars_mate_white_wins(client, make_game, play_moves):
	p1, p2, game = make_game()
	client.post(f"/games/{game['id']}/pause", json={"player_id": p1["id"]})

	after = play_moves(game["id"], p1, p2, SCHOLARS_MATE_7_PLIES)
	assert after["status"] == "checkmate"
	assert after["winner_id"] == p1["id"]
	assert after["pause_requested_by"] is None
	assert after["resume_requested_by"] is None
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None

	winner = client.get(f"/games/{game['id']}/winner")
	assert winner.status_code == 200
	assert winner.json()["id"] == p1["id"]
	assert winner.json()["current_game_id"] is None

	assert client.post(f"/games/{game['id']}/move", json={"player_id": p2["id"], "uci": "a7a6"}).status_code == 409


# Vérifie le mat du lion (victoire des Noirs), /winner et la libération des deux joueurs
def test_fools_mate_black_wins(client, make_game, play_moves):
	p1, p2, game = make_game()
	after = play_moves(game["id"], p1, p2, FOOLS_MATE_4_PLIES)

	assert after["status"] == "checkmate"
	assert after["winner_id"] == p2["id"]
	assert after["pause_requested_by"] is None
	assert after["resume_requested_by"] is None
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None

	winner = client.get(f"/games/{game['id']}/winner")
	assert winner.status_code == 200
	assert winner.json()["id"] == p2["id"]
	assert winner.json()["current_game_id"] is None

	assert client.post(f"/games/{game['id']}/move", json={"player_id": p1["id"], "uci": "a2a3"}).status_code == 409


# Vérifie qu'une vraie position de pat renvoie "draw", sans gagnant (/winner -> 409), et bloque tout nouveau coup
def test_stalemate_returns_draw(client, make_game, play_moves):
	p1, p2, game = make_game()
	after = play_moves(game["id"], p1, p2, STALEMATE_19_PLIES)

	board = chess.Board(after["fen"])
	assert board.is_stalemate()
	assert after["status"] == "draw"
	assert after["winner_id"] is None
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None
	assert client.get(f"/games/{game['id']}/winner").status_code == 409
	assert client.post(f"/games/{game['id']}/move", json={"player_id": p2["id"], "uci": "g7g6"}).status_code == 409


# Vérifie qu'une vraie partie finissant en roi contre roi (matériel insuffisant) renvoie "draw"
def test_insufficient_material_king_vs_king_returns_draw(client, make_game, play_moves):
	p1, p2, game = make_game()
	after = play_moves(game["id"], p1, p2, KING_VS_KING_64_PLIES)

	board = chess.Board(after["fen"])
	assert len(board.piece_map()) == 2
	assert board.is_insufficient_material()
	assert after["status"] == "draw"
	assert after["winner_id"] is None
	assert players[p1["id"]].current_game_id is None
	assert players[p2["id"]].current_game_id is None
	assert client.get(f"/games/{game['id']}/winner").status_code == 409
	assert client.post(f"/games/{game['id']}/move", json={"player_id": p1["id"], "uci": "b1c1"}).status_code == 409


# Vérifie qu'après n'importe quelle fin réelle (mat, pat ou roi contre roi), les 2 joueurs peuvent relancer une partie
@pytest.mark.parametrize(
	"endgame_moves",
	[
		pytest.param(SCHOLARS_MATE_7_PLIES, id="checkmate"),
		pytest.param(STALEMATE_19_PLIES, id="stalemate"),
		pytest.param(KING_VS_KING_64_PLIES, id="king_vs_king"),
	],
)
def test_players_can_start_new_game_after_endgame(make_game, play_moves, endgame_moves):
	p1, p2, finished_game = make_game()
	play_moves(finished_game["id"], p1, p2, endgame_moves)

	# Relance une nouvelle partie avec les deux mêmes joueurs (couleurs inversées)
	_, _, next_game = make_game(white=p2, black=p1)
	assert next_game["id"] != finished_game["id"]
	assert next_game["status"] == "ongoing"
	assert players[p1["id"]].current_game_id == next_game["id"]
	assert players[p2["id"]].current_game_id == next_game["id"]


# Documente que python-chess is_game_over() ne termine pas la partie sur une simple triple répétition (sans claim_draw=True)
def test_threefold_repetition_does_not_auto_draw(make_game, play_moves):
	p1, p2, game = make_game()
	after = play_moves(
		game["id"],
		p1,
		p2,
		["g1f3", "g8f6", "f3g1", "f6g8", "g1f3", "g8f6", "f3g1", "f6g8"],
	)
	assert after["status"] == "ongoing"
