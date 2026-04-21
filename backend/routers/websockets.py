"""WebSocket router for the admin live-progress monitor.

The WebSocket is mounted on the main FastAPI app (not APIRouter) because
`app.websocket` is the cleanest way to handle WS handshakes. Exposed here
as a callable that `server.py` binds during startup.
"""
import asyncio as _asyncio

from fastapi import HTTPException, Query, WebSocket, WebSocketDisconnect

from core import db, logger, decode_token
from grading import build_live_progress


def register_websockets(app):
    """Wire the WS endpoints onto the given FastAPI app."""

    @app.websocket("/api/ws/admin/live-progress/{test_id}")
    async def ws_live_progress(websocket: WebSocket, test_id: str, token: str = Query(...)):
        """Admin WS pushing live-progress every 2.5s. Auth via ?token=<admin_jwt>."""
        try:
            p = decode_token(token)
            if p.get("role") != "admin":
                await websocket.close(code=4403)
                return
            admin = await db.admins.find_one({"id": p["sub"]})
            if not admin:
                await websocket.close(code=4401)
                return
        except HTTPException:
            await websocket.close(code=4401)
            return

        await websocket.accept()
        try:
            while True:
                payload = await build_live_progress(test_id)
                await websocket.send_json(payload)
                await _asyncio.sleep(2.5)
        except WebSocketDisconnect:
            return
        except Exception as e:
            if "1005" in str(e) or "1006" in str(e):
                return
            logger.error(f"WS live-progress error: {e}")
            try:
                await websocket.close()
            except Exception:
                pass
