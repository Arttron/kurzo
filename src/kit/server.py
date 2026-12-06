from fastapi import FastAPI

HOST = '127.0.0.1'
PORT = 8710


def create_app() -> FastAPI:
    app = FastAPI(title='Local AI Kit')

    @app.get('/api/health')
    async def health():
        return {"status": "ok", "version": "0.1.0"}

    return app

app = create_app()
