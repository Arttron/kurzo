import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from kit import service

HOST = '127.0.0.1'
PORT = 8710


def create_app() -> FastAPI:
    app = FastAPI(title='Local AI Kit')
    app.state.runs = {}

    @app.get('/api/health')
    async def health():
        return {"status": "ok", "version": "0.1.0"}

    @app.get('/api/config')
    async def get_config():
        from kit.config import get_settings
        return {"ollama_url": get_settings().ollama_url}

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

app = create_app()
