# from typing import Literal # je sais pas a quoi sa sert donc en com
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel#, Field # je sais pas a quoi sa sert donc en com
# from fastapi.responses import PlainTextResponse # je sais pas a quoi sa sert donc en com
import chess
from schemas import Player, Game, MoveCreate, ResignCreate
from store import players, games


###TEST
from fastapi import FastAPI
from routers import players, games

app = FastAPI()

app.include_router(players.router)
app.include_router(games.router)