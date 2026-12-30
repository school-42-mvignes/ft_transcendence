from fastapi import APIRouter, HTTPException
from schemas import Player, PlayerCreate
from store import players

router = APIRouter(prefix="/players", tags=["player"])

@router.post("/", response_model=Player, status_code=201)
def create_player(data : PlayerCreate):
	new_id = len(players) + 1
	new_player = Player(id=new_id, username=data.username, elo=data.elo)
	players[new_id] = new_player
	return players[new_id]

@router.get("/", response_model=list[Player])
def list_players():
	return list(players.values())

@router.get("/{player_id}", response_model=Player)
def get_player(player_id: int):
	if player_id not in players:
		raise HTTPException(status_code=404, detail="get_player: Joueur introuvable")
	return players[player_id]