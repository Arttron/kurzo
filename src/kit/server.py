from fastapi import FastAPI

HOST = '127.0.0.1'
PORT = 8710


def create_app() -> FastAPI:
    app = FastAPI(title='Local AI Kit')

    @app.get('/api/health')
    async def health():
        return {"status": "ok", "version": "0.1.0"}

    @app.get('/api/config')
    async def get_config():
        from kit.config import get_settings
        return {"ollama_url": get_settings().ollama_url}

    return app

app = create_app()
