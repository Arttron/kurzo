"""Channels API router for the FastAPI app."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

if TYPE_CHECKING:
    from kit.channels.manager import ChannelManager


class TokenRequest(BaseModel):
    token: str


def create_channels_router(get_manager):
    """Return an APIRouter that manages channel bots.

    *get_manager* is a lambda returning the ChannelManager instance
    (so the manager can reference ``app.state`` without circular refs).
    """

    router = APIRouter()

    @router.get('/api/channels')
    def get_status():
        manager = get_manager()
        return manager.status()

    # --- telegram token ----------------------------------------------------

    @router.put('/api/channels/telegram/token')
    def put_token(req: TokenRequest):
        manager = get_manager()
        if not manager.build.enabled('channels.telegram'):
            raise HTTPException(status_code=409, detail='Telegram is turned off in this kit')
        if len(req.token) < 1:
            raise HTTPException(status_code=400, detail='Token must not be empty')
        try:
            result = manager.set_token(req.token)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f'Invalid token: {exc}') from None
        return result

    @router.delete('/api/channels/telegram/token')
    def delete_token():
        manager = get_manager()
        if not manager.build.enabled('channels.telegram'):
            raise HTTPException(status_code=409, detail='Telegram is turned off in this kit')
        manager.clear_token()
        return manager.status()['telegram']

    # --- pairing -----------------------------------------------------------

    @router.post('/api/channels/telegram/pairing-code')
    def post_pairing_code():
        manager = get_manager()
        if not manager.build.enabled('channels.telegram'):
            raise HTTPException(status_code=409, detail='Telegram is turned off in this kit')
        p = manager.pairing()
        code = p.new_code()
        return {'code': code, 'expires': p.expires}

    @router.delete('/api/channels/telegram/paired/{chat_id}')
    def delete_paired(chat_id: int):
        manager = get_manager()
        if not manager.build.enabled('channels.telegram'):
            raise HTTPException(status_code=409, detail='Telegram is turned off in this kit')
        p = manager.pairing()
        p.unpair(chat_id)
        return manager.status()['telegram']

    return router
