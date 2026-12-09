"""Knowledge-bases API router – KB CRUD, document management, and watch."""

import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from kit.build_config import BuildConfig
from kit.kb_store import KbStore
from kit.kbs import DEFAULT_ID


def create_kbs_router(get_registry, build: BuildConfig, get_watcher=None, on_change=None) -> APIRouter:
    router = APIRouter()

    def _meta(kb_id: str) -> dict:
        meta = get_registry().get(kb_id)
        if meta is None:
            raise HTTPException(status_code=404, detail='KB not found')
        return meta

    # ── KB list ──────────────────────────────────────────────────────────
    @router.get('/api/kbs')
    def list_kbs():
        return {'kbs': get_registry().list()}

    # ── KB create ────────────────────────────────────────────────────────
    @router.post('/api/kbs', status_code=201)
    def create_kb(body: dict):
        try:
            meta = get_registry().create(body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if on_change is not None:
            on_change(meta['id'], 'created')
        return meta

    # ── KB get ───────────────────────────────────────────────────────────
    @router.get('/api/kbs/{kb_id}')
    def get_kb(kb_id: str):
        return _meta(kb_id)

    # ── KB update ────────────────────────────────────────────────────────
    @router.patch('/api/kbs/{kb_id}')
    def update_kb(kb_id: str, body: dict):
        try:
            meta = get_registry().update(kb_id, body)
        except KeyError:
            raise HTTPException(status_code=404, detail='KB not found')
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if on_change is not None:
            on_change(kb_id, 'updated')
        return meta

    # ── KB delete ────────────────────────────────────────────────────────
    @router.delete('/api/kbs/{kb_id}')
    def delete_kb(kb_id: str):
        meta = get_registry().get(kb_id)
        if meta is None:
            raise HTTPException(status_code=404, detail='KB not found')
        if meta.get('system') or kb_id == DEFAULT_ID:
            raise HTTPException(status_code=409, detail='System KB cannot be deleted')
        if on_change is not None:
            on_change(kb_id, 'deleted')
        get_registry().delete(kb_id)
        return {'id': kb_id, 'deleted': True}

    # ── Docs list ────────────────────────────────────────────────────────
    @router.get('/api/kbs/{kb_id}/docs')
    def list_docs(kb_id: str):
        _meta(kb_id)
        return {'documents': get_registry().store(kb_id).list()}

    # ── Docs upload ──────────────────────────────────────────────────────
    @router.post('/api/kbs/{kb_id}/docs')
    def upload_docs(kb_id: str, files: list[UploadFile] = File(...)):
        _meta(kb_id)
        documents = []
        with tempfile.TemporaryDirectory() as tmpdir:
            for upload in files:
                name = Path(upload.filename or 'file').name
                dest = Path(tmpdir) / name
                dest.write_bytes(upload.file.read())
                try:
                    KbStore.safe_name(name)
                    md = get_registry().store(kb_id).add(dest, get_registry().view(kb_id))
                    chunk_max = build.get('kb.chunk_max_chars', 1200)
                    count = get_registry().index(kb_id).index_markdown(name, md, chunk_max)
                    documents.append({'name': name, 'chunks': count, 'error': None})
                except ValueError as exc:
                    documents.append({'name': name, 'chunks': 0, 'error': str(exc)})
        return {'documents': documents}

    # ── Doc get ──────────────────────────────────────────────────────────
    @router.get('/api/kbs/{kb_id}/docs/{name}')
    def get_doc(kb_id: str, name: str):
        _meta(kb_id)
        try:
            KbStore.safe_name(name)
        except ValueError:
            raise HTTPException(status_code=404, detail='Not found')
        try:
            text = get_registry().store(kb_id).read(name)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail='Not found')
        return {'name': name, 'markdown': text}

    # ── Doc update ───────────────────────────────────────────────────────
    @router.put('/api/kbs/{kb_id}/docs/{name}')
    def update_doc(kb_id: str, name: str, body: dict):
        _meta(kb_id)
        try:
            KbStore.safe_name(name)
        except ValueError:
            raise HTTPException(status_code=404, detail='Not found')
        try:
            get_registry().store(kb_id).write(name, body['markdown'])
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail='Not found')
        chunk_max = build.get('kb.chunk_max_chars', 1200)
        count = get_registry().index(kb_id).index_markdown(name, body['markdown'], chunk_max)
        return {'name': name, 'chunks': count}

    # ── Doc delete ───────────────────────────────────────────────────────
    @router.delete('/api/kbs/{kb_id}/docs/{name}')
    def delete_doc(kb_id: str, name: str):
        _meta(kb_id)
        try:
            KbStore.safe_name(name)
        except ValueError:
            raise HTTPException(status_code=404, detail='Not found')
        removed = get_registry().store(kb_id).delete(name)
        if removed:
            get_registry().index(kb_id).remove_doc(name)
        if not removed:
            raise HTTPException(status_code=404, detail='Not found')
        return {'name': name, 'removed': removed}

    # ── Watch (optional) ────────────────────────────────────────────────
    if get_watcher is not None:
        @router.get('/api/kbs/{kb_id}/watch')
        def get_watch_status(kb_id: str):
            _meta(kb_id)
            w = get_watcher(kb_id)
            if w is None:
                return {'enabled': False}
            return {'enabled': build.enabled('kb.watch'), **w.status()}

        @router.post('/api/kbs/{kb_id}/watch/scan')
        def trigger_scan(kb_id: str):
            _meta(kb_id)
            w = get_watcher(kb_id)
            if w is None:
                raise HTTPException(status_code=404, detail='Watcher not available')
            return w.scan()

    return router
