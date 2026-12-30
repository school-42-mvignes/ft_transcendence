from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
import chess
from schemas import Game, GameCreate, MoveCreate, Player, ResignCreate, PauseCreate, ResumeCreate
from store import games, players
import time
from typing import Literal

router = APIRouter(prefix="/games", tags=["game"])

@router.post("/", response_model=Game, status_code=201)
def create_game(data : GameCreate):
	#Verif
	if data.white_player_id not in players or data.black_player_id not in players:
		raise HTTPException(status_code=404, detail="create_game: Joueur introuvable")
	if data.white_player_id == data.black_player_id:
		raise HTTPException(status_code=400, detail="create_game: id player identique")
	if players[data.white_player_id].current_game_id is not None or players[data.black_player_id].current_game_id is not None:
		raise HTTPException(status_code=409, detail="create_game: Un joueur est deja dans une partie")

	new_id = len(games) + 1
	new_game = Game(id=new_id, white_player_id=data.white_player_id, black_player_id=data.black_player_id)
	games[new_id] = new_game
	players[data.white_player_id].current_game_id = new_id
	players[data.black_player_id].current_game_id = new_id
	games[new_id].time_black = data.initial_time
	games[new_id].time_white = data.initial_time
	return games[new_id]


@router.get("/", response_model=list[Game])
def list_games():
	return list(games.values())

@router.get("/{game_id}", response_model=Game)
def get_game(game_id : int):
	if game_id not in games:
		raise HTTPException(status_code=404, detail="get_game: Game introuvable")
	return games[game_id]

@router.get("/{game_id}/board", response_class=PlainTextResponse)
def get_board(game_id : int):
	if game_id not in games:
		raise HTTPException(status_code=404, detail="get_board: Game introuvable")
	board = chess.Board(games[game_id].fen)
	return str(board)

@router.get("/{game_id}/winner", response_model=Player)
def get_winner(game_id : int) -> Player:
	if game_id not in games:
		raise HTTPException(status_code=404, detail="get_winner: Game introuvable")
	if games[game_id].winner_id is None:
		raise HTTPException(status_code=409, detail="get_winner: Aucun winner pour le moment")
	return players[games[game_id].winner_id]




def _get_turn_players(game: Game, board: chess.Board) -> tuple[int, int]:
	"""Retourne (id_joueur_actif, id_adversaire)"""
	if board.turn == chess.WHITE:
		return game.white_player_id, game.black_player_id
	return game.black_player_id, game.white_player_id

def _set_active_time(game: Game, is_white: bool, value: float) -> None:
	if is_white:
		game.time_white = value
	else:
		game.time_black = value

def _finish_game(game: Game, status: Literal["checkmate", "draw", "resigned", "timeout"], winner_id: int | None = None,) -> None:
	game.status = status
	game.winner_id = winner_id
	game.pause_requested_by = None
	game.resume_requested_by = None
	players[game.white_player_id].current_game_id = None
	players[game.black_player_id].current_game_id = None

def _check_timeout(game: Game, board: chess.Board) -> tuple[float, float]:
	"""Verifie le timeout et retourne (now, temps_restant) si le joueur a encore du temps"""
	now = time.monotonic()
	is_white = board.turn == chess.WHITE
	current_time = game.time_white if is_white else game.time_black
	if game.last_move_at is None:
		return now, current_time
	elapsed = now - game.last_move_at
	remaining = current_time - elapsed

	if remaining <= 0:
		_set_active_time(game, is_white, 0.0)
		_, opponent_id = _get_turn_players(game, board)
		_finish_game(game, "timeout", opponent_id)
		raise HTTPException(status_code=409, detail="Temps ecoule")

	return now, remaining

def _get_game_for_player(game_id: int, player_id: int, allowed_statuses: tuple[str, ...] = ("ongoing",),) -> Game:
	if game_id not in games:
		raise HTTPException(status_code=404, detail="Game introuvable")
	game = games[game_id]
	if game.status not in allowed_statuses:
		raise HTTPException(status_code=409, detail="Status de la game invalide pour cette action")
	if player_id not in (game.white_player_id, game.black_player_id):
		raise HTTPException(status_code=403, detail="Joueur absent de la partie")
	return game



@router.post("/{game_id}/move", response_model=Game)
def play_move(game_id: int, data: MoveCreate) -> Game:
	#verif trouver game et player
	# if game_id not in games:
	# 	raise HTTPException(status_code=404, detail="play_move: Game introuvable")
	# if games[game_id].status != "ongoing":
	# 	raise HTTPException(status_code=409, detail="play_move: Game pas jouable")
	#nouveau code
	#verif ID avec ID in game
	# if data.player_id != games[game_id].white_player_id and data.player_id != games[game_id].black_player_id:
	# 	raise HTTPException(status_code=403, detail="play_move: ID player n'est pas retrouver avec l'ID d'un joueur de la game")
	_get_game_for_player(game_id, data.player_id)

	board = chess.Board(games[game_id].fen)

	#verif si cest la bonne personne qui envoie la requete
	is_white = board.turn == chess.WHITE
	id_attendu, _ = _get_turn_players(games[game_id], board)
	if data.player_id != id_attendu:
		raise HTTPException(status_code=403, detail="play_move: Pas le bonne id attendu")

	#verif timeout
	now, remaining = _check_timeout(games[game_id], board)

	#verif si le coup est jouable
	try:
		move = chess.Move.from_uci(data.uci)
	except ValueError:
		raise HTTPException(status_code=400, detail="play_move: Format UCI invalide")

	if move not in board.legal_moves:
		raise HTTPException(status_code=400, detail="play_move: Coup illegal")

	#appliquer le coup
	board.push(move=move)
	games[game_id].fen = board.fen()
	games[game_id].moves.append(data.uci)
	_set_active_time(games[game_id], is_white, remaining)
	games[game_id].last_move_at = now
	games[game_id].pause_requested_by = None

	#verif fin de partie
	if board.is_checkmate():
		_finish_game(games[game_id], "checkmate", data.player_id)
	elif board.is_game_over():
		_finish_game(games[game_id], "draw")

	return games[game_id]



@router.post("/{game_id}/resign", response_model=Game)
def play_resign(game_id: int, data: ResignCreate) -> Game:
	#verif trouver game et player
	# if game_id not in games:
	# 	raise HTTPException(status_code=404, detail="play_resign: Game introuvable")
	# if games[game_id].status not in ("ongoing", "paused"):
	# 	raise HTTPException(status_code=409, detail="play_resign: Game pas jouable")
	#verif ID avec ID in game
	# if data.player_id != games[game_id].white_player_id and data.player_id != games[game_id].black_player_id:
	# 	raise HTTPException(status_code=403, detail="play_resign: ID player n'est pas retrouver avec l'ID d'un joueur de la game")
	#nouveau coide
	_get_game_for_player(game_id, data.player_id, ("ongoing", "paused"))


	#abandon
	if data.player_id == games[game_id].white_player_id:
		winner_id = games[game_id].black_player_id
	else:
		winner_id = games[game_id].white_player_id
	_finish_game(games[game_id], "resigned", winner_id)

	return games[game_id]



@router.post("/{game_id}/pause")
def pause_game(game_id: int, data: PauseCreate) -> Game:
	#verif trouver game et player
	# if game_id not in games:
	# 	raise HTTPException(status_code=404, detail="pause_game: Game introuvable")
	# if games[game_id].status != "ongoing":
	# 	raise HTTPException(status_code=409, detail="pause_game: Game pas jouable")
	# if data.player_id != games[game_id].white_player_id and data.player_id != games[game_id].black_player_id:
	# 	raise HTTPException(status_code=403, detail="pause_game: Joueur absent de la partie")
	#nouveau code
	_get_game_for_player(game_id, data.player_id)

	#verif pause
	if games[game_id].pause_requested_by is None:
		games[game_id].pause_requested_by = data.player_id
		return games[game_id]
	if games[game_id].pause_requested_by == data.player_id:
		raise HTTPException(status_code=409, detail="pause_game: Pause deja demander par le joueur")

	#pause
	if games[game_id].pause_requested_by != data.player_id and games[game_id].pause_requested_by is not None:
		board = chess.Board(games[game_id].fen)
		is_white = board.turn == chess.WHITE
		_, remaining = _check_timeout(games[game_id], board)

		_set_active_time(games[game_id], is_white, remaining)
		games[game_id].status = "paused"
		games[game_id].pause_requested_by = None
		return games[game_id]
	
	return games[game_id]



@router.post("/{game_id}/resume")
def resume_game(game_id: int, data: ResumeCreate) -> Game:
	#verif trouver game et player
	# if game_id not in games:
	# 	raise HTTPException(status_code=404, detail="resume_game: Game introuvable")
	# if games[game_id].status != "paused":
	# 	raise HTTPException(status_code=409, detail="resume_game: Game pas en pause")
	# if data.player_id != games[game_id].white_player_id and data.player_id != games[game_id].black_player_id:
	# 	raise HTTPException(status_code=403, detail="resume_game: Joueur absent de la partie")
	#nouveau ccode
	_get_game_for_player(game_id, data.player_id, ("paused",))

	#verif reprise
	if games[game_id].resume_requested_by is None:
		games[game_id].resume_requested_by = data.player_id
		return games[game_id]
	if games[game_id].resume_requested_by == data.player_id:
		raise HTTPException(status_code=409, detail="resume_game: Reprise deja demander par le joueur")

	#reprise
	if games[game_id].resume_requested_by != data.player_id and games[game_id].resume_requested_by is not None:
		if games[game_id].last_move_at is not None:
			games[game_id].last_move_at = time.monotonic()
		games[game_id].status = "ongoing"
		games[game_id].resume_requested_by = None

	return games[game_id]