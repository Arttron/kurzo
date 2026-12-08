"""Chats API router – chat conversations with optional knowledge-base search."""

import json
from typing import Callable

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from kit import chat as chat_mod
from kit.ask_api import sse
from kit.build_config import BuildConfig
from kit.chats import ChatStore


def create_chats_router(
    get_chats: Callable[[], ChatStore],
    get_index: Callable | None,
    get_runs: Callable[[], dict],
    build: BuildConfig,
    excerpts_fn: Callable | None = None,
) -> APIRouter:
    from pydantic import BaseModel, Field

    class NewChat(BaseModel):
        title: str = ''
        use_kb: bool | None = None
        run_id: str | None = None
        kb_ids: list[str] | None = None

    class ChatPatch(BaseModel):
        title: str | None = None
        use_kb: bool | None = None
        kb_ids: list[str] | None = None

    class NewMessage(BaseModel):
        content: str = Field(min_length=1)
        lang: str | None = None

    kb_on = get_index is not None or excerpts_fn is not None

    router = APIRouter()

    @router.get('/api/chats')
    def list_chats(run_id: str | None = None):
        return {'chats': get_chats().list(run_id=run_id)}

    @router.post('/api/chats')
    def create_chat(body: NewChat):
        if body.kb_ids is not None:
            kb_ids = body.kb_ids
        elif body.use_kb is not None:
            kb_ids = ['main'] if body.use_kb else []
        else:
            kb_ids = ['main'] if build.get('chat.kb_default', False) else []
        if not kb_on:
            kb_ids = []
        if body.run_id is not None:
            run = get_runs().get(body.run_id)
            if run is None:
                raise HTTPException(status_code=404, detail='Run not found')
            if kb_on and body.kb_ids is None:
                kb_ids = ['reconcile']
        return get_chats().create(title=body.title, kb_ids=kb_ids, run_id=body.run_id)

    @router.get('/api/chats/{chat_id}')
    def get_chat(chat_id: str):
        chat = get_chats().get(chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail='Chat not found')
        return {'chat': chat, 'messages': get_chats().messages(chat_id)}

    @router.patch('/api/chats/{chat_id}')
    def patch_chat(chat_id: str, body: ChatPatch):
        chat = get_chats().get(chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail='Chat not found')
        if not kb_on:
            # Without KB, force kb off so existing kb_ids are cleared
            updated = get_chats().update(chat_id, title=body.title, kb_ids=[])
        else:
            # kb_ids takes precedence; fall back to legacy use_kb -> ['main'] / []
            kb_ids = body.kb_ids
            if kb_ids is None and body.use_kb is not None:
                kb_ids = ['main'] if body.use_kb else []
            updated = get_chats().update(chat_id, title=body.title, kb_ids=kb_ids)
        return updated

    @router.delete('/api/chats/{chat_id}')
    def delete_chat(chat_id: str):
        if not get_chats().delete(chat_id):
            raise HTTPException(status_code=404, detail='Chat not found')
        return {'id': chat_id, 'removed': True}

    @router.post('/api/chats/{chat_id}/messages')
    def send_message(chat_id: str, body: NewMessage):
        chat = get_chats().get(chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail='Chat not found')

        def generator():
            history = get_chats().history(chat_id, int(build.get('chat.history_turns', 6)))
            get_chats().add_message(chat_id, 'user', body.content)

            excerpts = None
            sources = None

            if chat['kb_ids'] and kb_on:
                yield sse('progress', {'stage': 'search'})
                run = get_runs().get(chat['run_id']) if chat['run_id'] else None
                excerpts = excerpts_fn(chat['kb_ids'], body.content, run) if excerpts_fn is not None else get_index().excerpts(body.content, run)
                sources = [{'n': e.n, 'source': e.source, 'text': e.text} for e in excerpts]
                yield sse('sources', sources)
                yield sse('progress', {'stage': 'generate', 'count': len(excerpts)})
            else:
                yield sse('progress', {'stage': 'generate', 'count': 0})

            parts = []
            try:
                for piece in chat_mod.stream_chat(body.content, history, excerpts, lang=body.lang):
                    parts.append(piece)
                    yield sse('token', piece)
            except chat_mod.ChatError as exc:
                yield sse('error', str(exc))

            answer = ''.join(parts)
            msg = get_chats().add_message(chat_id, 'assistant', answer, sources) if answer else None
            yield sse('done', {
                'message_id': msg['id'] if msg else None,
                'title': get_chats().get(chat_id)['title'],
            })

        return StreamingResponse(
            generator(),
            media_type='text/event-stream',
            headers={'Cache-Control': 'no-cache'},
        )

    return router
