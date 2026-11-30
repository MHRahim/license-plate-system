import asyncio
import json
import websockets
from PySide6.QtCore import QThread, Signal

class WebSocketWorker(QThread):
    message_received = Signal(dict)

    def __init__(self, ws_url: str = "ws://127.0.0.1:8000/ws/detections"):
        super().__init__()
        self.ws_url = ws_url
        self._running = True

    def stop(self):
        self._running = False
        self.wait(2000)

    def run(self):
        asyncio.run(self._listen())

    async def _listen(self):
        while self._running:
            try:
                async with websockets.connect(self.ws_url) as ws:
                    while self._running:
                        raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
                        self.message_received.emit(json.loads(raw))
            except asyncio.TimeoutError:
                continue
            except Exception:
                await asyncio.sleep(3)
