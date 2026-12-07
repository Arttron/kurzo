"""Knowledge-base API router – document CRUD and indexing."""

import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from kit.build_config import BuildConfig
from kit.kb_store import KbStore
from kit.search import SearchIndex


def create_kb_router(get_index, get_kb, build: BuildConfig, get_watcher=None) -> APIRouter:
    router = APIRouter()

    if get_watcher is not None:
        @router.get('/api/kb/watch')
        def get_watch_status():
            watcher = get_watcher()
            return {'enabled': build.enabled('kb.watch'), **watcher.status()}

        @router.post('/api/kb/watch/scan')
        def trigger_scan():
            return get_watcher().scan()

    @router.get('/api/kb/docs')
    def list_docs():
        return {'documents': get_kb().list()}

    @router.post('/api/kb/docs')
    def upload_docs(files: list[UploadFile] = File(...)):
        documents = []
        with tempfile.TemporaryDirectory() as tmpdir:
            for upload in files:
                name = Path(upload.filename or 'file').name
                dest = Path(tmpdir) / name
                dest.write_bytes(upload.file.read())
                try:
                    KbStore.safe_name(name)
                    md = get_kb().add(dest, build)
                    chunk_max = build.get('kb.chunk_max_chars', 1200)
                    count = get_index().index_markdown(name, md, chunk_max)
                    documents.append({'name': name, 'chunks': count, 'error': None})
                except ValueError as exc:
                    documents.append({'name': name, 'chunks': 0, 'error': str(exc)})
        return {'documents': documents}

    # Backward-compatible alias (UI and tests call /api/index)
    router.add_api_route('/api/index', upload_docs, methods=['POST'])

    @router.get('/api/kb/docs/{name}')
    def get_doc(name: str):
        try:
            KbStore.safe_name(name)
        except ValueError:
            raise HTTPException(status_code=404, detail='Not found')
        try:
            text = get_kb().read(name)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail='Not found')
        return {'name': name, 'markdown': text}

    @router.put('/api/kb/docs/{name}')
    def update_doc(name: str, body: dict):
        try:
            KbStore.safe_name(name)
        except ValueError:
            raise HTTPException(status_code=404, detail='Not found')
        try:
            get_kb().write(name, body['markdown'])
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail='Not found')
        chunk_max = build.get('kb.chunk_max_chars', 1200)
        count = get_index().index_markdown(name, body['markdown'], chunk_max)
        return {'name': name, 'chunks': count}

    @router.delete('/api/kb/docs/{name}')
    def delete_doc(name: str):
        try:
            KbStore.safe_name(name)
        except ValueError:
            raise HTTPException(status_code=404, detail='Not found')
        removed = get_kb().delete(name)
        if removed:
            get_index().remove_doc(name)
        if not removed:
            raise HTTPException(status_code=404, detail='Not found')
        return {'name': name, 'removed': removed}

    return router
