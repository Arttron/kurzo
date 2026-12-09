"""API router for managing LLM provider configuration."""

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import JSONResponse

from kit import providers


def create_providers_router(build, reindexer=None):
    router = APIRouter()

    @router.get("/api/providers")
    def get_providers():
        roles = providers.load(build)
        return {
            "kinds": list(providers.KINDS),
            "default_urls": dict(providers.DEFAULT_URLS),
            "allow_remote": bool(build.get("providers.allow_remote", False)),
            "roles": roles,
            "reindex": reindexer.status() if reindexer else None,
        }

    @router.put("/api/providers/{role}")
    def put_provider(role: str, body: dict):
        if role not in providers.ROLES:
            raise HTTPException(status_code=404, detail=f"Unknown role {role!r}")
        old = providers.load(build)[role]
        try:
            new = providers.save(build, role, body)
        except providers.ProviderError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if reindexer and role == "embed":
            old_kind = old.get("kind")
            old_url = old.get("url")
            old_model = old.get("model")
            new_kind = new.get("kind")
            new_url = new.get("url")
            new_model = new.get("model")
            if (old_kind, old_url, old_model) != (new_kind, new_url, new_model):
                reindexer.mark_needed()
        loaded = providers.load(build)[role]
        return {
            "role": role,
            **loaded,
            "reindex_needed": bool(reindexer and reindexer.status()["needed"]),
        }

    @router.put("/api/providers/{role}/key")
    def put_key(role: str, body: dict):
        if role not in providers.ROLES:
            raise HTTPException(status_code=404, detail=f"Unknown role {role!r}")
        raw = body.get("api_key")
        if not isinstance(raw, str):
            raise HTTPException(status_code=400, detail="Invalid API key")
        key = raw.strip()
        if not key or len(key) > 500:
            raise HTTPException(status_code=400, detail="Invalid API key")
        if key != raw:
            raise HTTPException(status_code=400, detail="Invalid API key")
        inner = key
        for ch in inner:
            if ch.isspace():
                raise HTTPException(status_code=400, detail="Invalid API key")
        providers.save_key(role, key)
        return {"role": role, "has_key": True}

    @router.delete("/api/providers/{role}/key")
    def delete_key(role: str):
        if role not in providers.ROLES:
            raise HTTPException(status_code=404, detail=f"Unknown role {role!r}")
        providers.clear_key(role)
        return {"role": role, "has_key": False}

    @router.post("/api/providers/{role}/test")
    def test_provider(role: str, body: dict = Body(default={})):
        if role not in providers.ROLES:
            raise HTTPException(status_code=404, detail=f"Unknown role {role!r}")
        keys = ("kind", "url", "model")
        if all(k in body for k in keys):
            try:
                cfg = providers.validate({k: body[k] for k in keys}, build)
            except providers.ProviderError as exc:
                return {"ok": False, "error": str(exc)}
        else:
            cfg = dict(providers.load(build)[role])
        cfg["api_key"] = body.get("api_key") or providers.load_key(role)
        try:
            models = providers.list_models(cfg)
            model = cfg["model"]
            model_found = (
                model in models
                or (":" not in model and model + ":latest" in models)
            )
            return {"ok": True, "models": models[:200], "model_found": model_found}
        except providers.ProviderError as exc:
            return {"ok": False, "error": str(exc)}

    @router.post("/api/providers/reindex")
    def post_reindex():
        if reindexer is None:
            raise HTTPException(status_code=409, detail="Reindexer not configured")
        started = reindexer.start()
        return JSONResponse(
            {"started": started, **reindexer.status()}, status_code=202
        )

    return router
