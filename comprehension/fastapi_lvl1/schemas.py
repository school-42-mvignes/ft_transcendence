from typing import Literal
from pydantic import BaseModel, Field
import chess
import time
from pydantic import BaseModel, Field

class PlayerCreate(BaseModel):
	username: str
	elo: int = 1200

class GameCreate(BaseModel):
	white_player_id: int
	black_player_id: int
	initial_time: float = Field(default=600, gt=0)

class Player(PlayerCreate):
	id: int
	current_game_id: int | None = None

class Game(GameCreate):
	id: int
	time_white: float = 600.0
	time_black: float = 600.0
	fen: str=chess.STARTING_FEN
	moves: list[str] =Field(default_factory=list)
	status: Literal["ongoing", "checkmate", "draw", "resigned", "timeout", "paused"] = "ongoing"
	winner_id: int | None = None
	last_move_at: float | None = None
	pause_requested_by: int | None = None
	resume_requested_by: int | None = None

class MoveCreate(BaseModel):
	player_id: int
	uci: str

class ResignCreate(BaseModel):
	player_id: int

class PauseCreate(BaseModel):
	player_id: int

class ResumeCreate(BaseModel):
	player_id: int