from fastapi import FastAPI
from routers import players, games

app = FastAPI()

app.include_router(players.router)
app.include_router(games.router)