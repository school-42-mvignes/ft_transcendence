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

# Vraie partie légale de 27 coups menant exactement à Kb1 contre Kc6 (matériel insuffisant)
KING_VS_KING_54_PLIES = [
	"e2e4", "d7d5",
	"e4d5", "d8d5",
	"d1e2", "d5a2",
	"e2h5", "a2a1",
	"h5h7", "a1b1",
	"h7h8", "b1c1",
	"h8g8", "c1c2",
	"g8f8", "e8d7",
	"f8f7", "c2b2",
	"d2d3", "b2f2",
	"e1d1", "f2g2",
	"f7g7", "g2h2",
	"g7f6", "h2h1",
	"d1d2", "h1g1",
	"f6b6", "g1f1",
	"b6b7", "f1d3",
	"d2c1", "d3f3",
	"b7a7", "f3g4",
	"a7a8", "g4f3",
	"a8b8", "f3g4",
	"b8c8", "d7d6",
	"c8d8", "d6c6",
	"d8e7", "g4f3",
	"e7d7", "c6c5",
	"d7c7", "c5b5",
	"c1b1", "f3c6",
	"c7c6", "b5c6",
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
	after = play_moves(game["id"], p1, p2, KING_VS_KING_54_PLIES)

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
		pytest.param(KING_VS_KING_54_PLIES, id="king_vs_king"),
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
	