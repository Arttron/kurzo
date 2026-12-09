import os
import tempfile
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from kit import convert, service
from kit.ask_api import create_router, data_dir, kb_dir, make_index, make_scorer, warmup, chats_path
from kit.build_config import BuildConfig, load_build_config
from kit.channels.manager import ChannelManager
from kit.channels_api import create_channels_router
from kit.chats import ChatStore
from kit.chats_api import create_chats_router
from kit.kb_api import create_kb_router
from kit.kb_store import KbStore
from kit.kbs import DEFAULT_ID, RECONCILE_ID, KbRegistry, kbs_root
from kit.multi_search import multi_excerpts
from kit.kb_watch import KbWatcher
from kit.kb_watchers import KbWatchers
from kit.kbs_api import create_kbs_router
from kit.providers_api import create_providers_router
from kit.reindex import Reindexer
from kit.system_info import create_system_router
from kit.settings import SettingsService
from kit.settings_api import create_settings_router

HOST = '127.0.0.1'
PORT = 8710


def create_app(index=None, kb=None, auto_index: bool = False, warmup_on_start: bool = False, watch_on_start: bool = False, build: BuildConfig | None = None, chats=None, channels_on_start: bool = False, load_settings: bool = False, registry=None) -> FastAPI:
    """Build the app. `index` is a SearchIndex (created lazily when None).

    auto_index: also add files from /api/reconcile and /api/demo to the search index.
    warmup_on_start: load the embedding, reranker and chat models in the background.
    watch_on_start: start the folder watcher on app startup.
    channels_on_start: start channel bots on app startup.
    """
    build = build or load_build_config()

    search = build.enabled('kb')

    @asynccontextmanager
    async def lifespan(app):
        def _start_watchers():
            if watch_on_start and search and build.enabled('kb.watch'):
                if multi:
                    get_watchers().start_all()
                else:
                    get_watcher().start()

        if warmup_on_start and search:
            # before serving: importing transformers from several threads at once fails
            # (request threads, folder watchers, the warm-up thread)
            convert.preload_imports(build)

            def _warm():
                _start_watchers()
                warmup(get_index())

            threading.Thread(target=_warm, daemon=True).start()
        else:
            _start_watchers()

        if channels_on_start and app.state.channels is not None:
            def _start_channels():
                app.state.channels.start()

            threading.Thread(target=_start_channels, daemon=True).start()

        yield

        if app.state.channels is not None:
            app.state.channels.stop()

        if app.state.watchers is not None:
            app.state.watchers.stop_all()

        if app.state.watcher is not None:
            app.state.watcher.stop()

        if app.state.chats is not None:
            app.state.chats.close()

    app = FastAPI(title='Local AI Kit', lifespan=lifespan)
    app.state.runs = {}
    app.state.index = index
    app.state.kb = kb
    app.state.chats = chats
    app.state.build = build
    app.state.watcher = None
    app.state.channels = None
    app.state.registry = registry
    registry_lock = threading.Lock()
    legacy = index is not None  # tests inject a single index
    multi = search and not legacy

    def get_registry():
        with registry_lock:
            if app.state.registry is None:
                reg = KbRegistry(build, kbs_root(), scorer=make_scorer(build))
                reg.migrate_legacy(kb_dir(), data_dir() / 'index.sqlite', list(build.get('kb.watch.paths', []) or []))
                reg.ensure_defaults()
                app.state.registry = reg
            return app.state.registry

    excerpts_fn = (lambda ids, q, run: multi_excerpts(get_registry(), ids, q, run)) if multi else None

    app.state.watchers = None

    def get_watchers():
        if app.state.watchers is None:
            app.state.watchers = KbWatchers(get_registry(), build)
        return app.state.watchers

    def get_index():
        if app.state.index is None:
            return get_registry().index(DEFAULT_ID)
        return app.state.index

    def get_kb():
        if app.state.kb is None:
            return get_registry().store(DEFAULT_ID)
        return app.state.kb

    def get_chats():
        if app.state.chats is None:
            path = chats_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            app.state.chats = ChatStore(str(path))
        return app.state.chats

    def get_watcher():
        if multi:
            return get_watchers().get(DEFAULT_ID)
        if app.state.watcher is None:
            app.state.watcher = KbWatcher(get_kb(), get_index, build)
        return app.state.watcher

    # --- channels ----------------------------------------------------------
    if build.enabled('channels'):
        app.state.channels = ChannelManager(
            build, get_chats, get_index if search else None, excerpts_fn=excerpts_fn
        )
        app.include_router(create_channels_router(lambda: app.state.channels))
    else:
        app.state.channels = None

    def index_paths(paths):
        if not auto_index or not search:
            return
        for path in paths:
            try:
                (app.state.index if legacy else get_registry().index(RECONCILE_ID)).index_file(path)
            except ValueError:
                pass  # unsupported file types are simply not searchable

    if search:
        app.include_router(create_router(get_index, lambda: app.state.runs))
        watch_available = build.enabled('kb.watch')
        app.include_router(create_kb_router(get_index, get_kb, build, get_watcher if watch_available else None))
        if multi:
            app.include_router(create_kbs_router(
                get_registry, build,
                (lambda kb_id: get_watchers().get(kb_id)) if watch_available else None,
                on_change=lambda kb_id, ev: get_watchers().on_change(kb_id, ev),
            ))

    if build.enabled('chat'):
        app.include_router(create_chats_router(get_chats, get_index if search else None, lambda: app.state.runs, build, excerpts_fn=excerpts_fn))

    @app.get('/api/health')
    async def health():
        return {"status": "ok", "version": "0.1.0"}

    @app.get('/api/config')
    async def get_config():
        from kit.config import get_settings
        return {"ollama_url": get_settings().ollama_url, **build.to_dict(), "enabled": build.enabled_modules()}

    # --- system info -------------------------------------------------------
    app.include_router(create_system_router(build))

    # --- settings ------------------------------------------------------------
    def on_settings_change(keys):
        if any(k.startswith('kb.docling') for k in keys):
            convert._converter_cache.clear()
        if any(k.startswith('kb.watch') for k in keys):
            if multi:
                if app.state.watchers is not None:
                    app.state.watchers.stop_all()
                    if build.enabled('kb.watch'):
                        app.state.watchers.start_all()
            elif app.state.watcher is not None:
                app.state.watcher.stop()
                app.state.watcher = None
                if search and build.enabled('kb.watch'):
                    get_watcher().start()
        if 'channels.telegram.enabled' in keys and app.state.channels is not None:
            app.state.channels.stop()
            if build.enabled('channels.telegram'):
                threading.Thread(target=app.state.channels.start, daemon=True).start()

    app.state.settings = SettingsService(build, on_settings_change) if load_settings else None

    if load_settings:
        from kit import providers
        providers.configure(build)

    def get_settings_service():
        if app.state.settings is None:
            app.state.settings = SettingsService(build, on_settings_change)
        return app.state.settings

    app.include_router(create_settings_router(get_settings_service))

    # --- model providers -----------------------------------------------------
    if build.enabled('providers'):
        app.state.reindexer = Reindexer(get_registry, build) if multi else None
        app.include_router(create_providers_router(build, app.state.reindexer))

    if build.enabled('reconcile'):
        @app.post('/api/reconcile')
        def reconcile(files: list[UploadFile] = File(...)):
            with tempfile.TemporaryDirectory() as tmpdir:
                written_paths: list[Path] = []
                for upload in files:
                    data = upload.file.read()
                    dest = Path(tmpdir) / Path(upload.filename or 'file').name
                    dest.write_bytes(data)
                    written_paths.append(dest)
                result = service.run_reconciliation(written_paths)
                index_paths(written_paths)
            run_id = uuid.uuid4().hex
            run = {'id': run_id, **result}
            app.state.runs[run_id] = run
            return run

        @app.post('/api/demo')
        def demo():
            demo_dir = Path(__file__).resolve().parents[2] / 'demo'
            if not demo_dir.exists():
                raise HTTPException(status_code=404, detail='Demo files not found')
            paths = sorted(
                p for p in demo_dir.iterdir()
                if p.suffix.lower() in ('.xlsx', '.csv', '.pdf')
            )
            result = service.run_reconciliation(paths)
            index_paths(paths)
            run_id = uuid.uuid4().hex
            run = {'id': run_id, **result}
            app.state.runs[run_id] = run
            return run

        @app.get('/api/runs/{run_id}')
        def get_run(run_id: str):
            run = app.state.runs.get(run_id)
            if run is None:
                raise HTTPException(status_code=404, detail='Run not found')
            return run

        @app.get('/api/runs/{run_id}/csv')
        def get_run_csv(run_id: str):
            run = app.state.runs.get(run_id)
            if run is None:
                raise HTTPException(status_code=404, detail='Run not found')
            return Response(
                content=service.to_csv(run),
                media_type='text/csv; charset=utf-8',
                headers={
                    'Content-Disposition': f'attachment; filename="reconciliation-{run_id}.csv"',
                },
            )

    static_dir = Path(__file__).parent / 'static'
    if static_dir.is_dir():
        # Mounted last so that /api/* routes take precedence.
        app.mount('/', StaticFiles(directory=static_dir, html=True), name='static')

    return app

app = create_app(auto_index=True, warmup_on_start=os.environ.get('KIT_WARMUP', '1') != '0', watch_on_start=True, channels_on_start=True, load_settings=True)
