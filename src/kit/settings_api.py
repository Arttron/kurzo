"""Settings API router for the FastAPI app."""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException


def create_settings_router(get_service):
    """Return an APIRouter exposing the settings endpoints.

    *get_service* is a lambda returning the SettingsService instance.
    """
    router = APIRouter()

    @router.get('/api/settings')
    def get_settings():
        svc = get_service()
        return svc.get()

    @router.patch('/api/settings')
    def patch_settings(body: dict = Body(...)):
        svc = get_service()
        try:
            return svc.patch(body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @router.post('/api/settings/reset')
    def reset_settings(body: dict = Body(default={})):
        svc = get_service()
        keys = body.get('keys')
        return svc.reset(keys)

    return router
