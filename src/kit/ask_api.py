"""Ask API router – indexing, SSE chat, and warm-up."""

import importlib.util
import json
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from kit import chat
from kit.build_config import BuildConfig
from kit.chat import ChatError, Excerpt
from kit.search import SearchIndex
from kit.store import Store

DEFAULT_DATA_DIR = Path.home() / 'Library' / 'Application Support' / 'LocalAIKit'


def data_dir() -> Path:
    raw = os.environ.get('KIT_DATA_DIR', '')
    if raw.strip():
        path = Path(raw)
    else:
        path = DEFAULT_DATA_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def make_index(build: BuildConfig | None = None) -> SearchIndex:
    build = build or BuildConfig()
    scorer = None
    if build.enabled('kb.rerank') and importlib.util.find_spec('sentence_transformers') is not None:
        from kit.rerank import CrossEncoderScorer

        scorer = CrossEncoderScorer(model_name=build.get('kb.rerank.model'))
    return SearchIndex(
        Store(data_dir() / 'index.sqlite'),
        scorer=scorer,
        top_k=build.get('kb.top_k'),
        rel_threshold=build.get('kb.rerank.rel_threshold'),
    )


def sse(event: str, data) -> str:
    return f'event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'


def warmup(index: SearchIndex) -> None:
    try:
        index.retrieve('apšilimas')
        list(chat.stream_answer('Labas', [Excerpt(1, 'warmup', 'Labas')]))
    except Exception:
        pass


def create_router(get_index, get_runs) -> APIRouter:
    from pydantic import BaseModel, Field

    class AskRequest(BaseModel):
        question: str = Field(min_length=1)
        run_id: str | None = None
        lang: str | None = None

    router = APIRouter()

    @router.post('/api/index')
    def index_files(files: list[UploadFile] = File(...)):
        documents = []
        with tempfile.TemporaryDirectory() as tmpdir:
            written_paths: list[Path] = []
            names: list[str] = []
            for upload in files:
                data = upload.file.read()
                name = Path(upload.filename or 'file').name
                dest = Path(tmpdir) / name
                dest.write_bytes(data)
                written_paths.append(dest)
                names.append(name)
            idx = get_index()
            for path, name in zip(written_paths, names):
                try:
                    count = idx.index_file(path)
                    documents.append({'name': name, 'chunks': count, 'error': None})
                except ValueError as exc:
                    documents.append({'name': name, 'chunks': 0, 'error': str(exc)})
        return {'documents': documents}

    @router.post('/api/ask')
    def ask(body: AskRequest):
        req = body
        run = get_runs().get(req.run_id) if req.run_id else None
        if req.run_id and run is None:
            raise HTTPException(status_code=404, detail='Run not found')

        def generator():
            yield sse('progress', {'stage': 'search'})
            excerpts = get_index().excerpts(req.question, run)
            yield sse('sources', [
                {'n': e.n, 'source': e.source, 'text': e.text}
                for e in excerpts
            ])
            yield sse('progress', {'stage': 'generate', 'count': len(excerpts)})
            try:
                for piece in chat.stream_answer(req.question, excerpts, **({'lang': req.lang} if req.lang else {})):
                    yield sse('token', piece)
            except ChatError as exc:
                yield sse('error', str(exc))
            yield sse('done', {})

        return StreamingResponse(
            generator(),
            media_type='text/event-stream',
            headers={'Cache-Control': 'no-cache'},
        )

    @router.post('/api/warmup')
    def warmup_route():
        warmup(get_index())
        return {'ok': True}

    return router
