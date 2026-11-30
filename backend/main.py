from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from backend.config import settings
from backend.routes import auth, vehicles, guests, blacklist, cameras, events
from backend.websocket_manager import ws_manager

app = FastAPI(title=settings.APP_NAME, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(vehicles.router)
app.include_router(guests.router)
app.include_router(blacklist.router)
app.include_router(cameras.router)
app.include_router(events.router)

@app.get("/health")
def health():
    return {"status": "ok", "service": settings.APP_NAME}

@app.websocket("/ws/detections")
async def detections_websocket(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
