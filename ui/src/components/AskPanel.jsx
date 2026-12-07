import { useState, useRef, useEffect } from 'react';
import '../ask.css';
import { askStream, chatStream } from '../askStream.js';
import { useI18n } from '../i18n.jsx';

/**
 * turnsFromMessages — pair each user message with the following assistant
 * message into the turn shape used by AskPanel.
 */
const NO_TURNS = [];

export function turnsFromMessages(messages) {
  const turns = [];
  for (let i = 0; i < messages.length; i++) {
    const user = messages[i];
    if (user.role !== 'user') continue;
    const assistant = i + 1 < messages.length && messages[i + 1].role === 'assistant'
      ? messages[i + 1]
      : null;
    turns.push({
      id: user.id,
      question: user.content,
      steps: [],
      answer: assistant?.content ?? '',
      sources: assistant?.sources ?? [],
      error: null,
      done: true,
    });
    if (assistant) i++; // skip the assistant message
  }
  return turns;
}

export default function AskPanel({
  runId,
  chatId,
  initialTurns = NO_TURNS,
  onTurnDone,
  onNewChat,
  headExtra,
  subtitle,
}) {
  const { t: tr, lang } = useI18n();
  const ASK = tr.ask;
  const [turns, setTurns] = useState([]);
  const [text, setText] = useState('');
  const [running, setRunning] = useState(false);
  const [now, setNow] = useState(Date.now());
  const controllerRef = useRef(null);
  const bodyRef = useRef(null);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setNow(Date.now()), 200);
    return () => clearInterval(id);
  }, [running]);

  // When chatId changes, abort any running stream and set turns from initialTurns
  useEffect(() => {
    if (controllerRef.current) {
      controllerRef.current.abort();
    }
    setTurns(initialTurns);
    setRunning(false);
  }, [chatId, initialTurns]);

  const update = (id, fn) =>
    setTurns((ts) => ts.map((t) => (t.id === id ? fn(t) : t)));

  const finishSteps = (t) => ({
    ...t,
    steps: t.steps.map((s) =>
      s.endedAt === null ? { ...s, endedAt: Date.now() } : s,
    ),
  });

  const send = async () => {
    const q = text.trim();
    if (!q || running) return;

    if (controllerRef.current) {
      controllerRef.current.abort();
    }
    const controller = new AbortController();
    controllerRef.current = controller;

    const id = Date.now();
    setTurns((ts) => [
      ...ts,
      {
        id,
        question: q,
        steps: [],
        answer: '',
        sources: [],
        error: null,
        done: false,
      },
    ]);
    setText('');
    setRunning(true);

    try {
      const handlers = {
        signal: controller.signal,
        onProgress: (p) => {
          update(id, (t) => {
            t = finishSteps(t);
            if (p.stage === 'search') {
              return {
                ...t,
                steps: [...t.steps, { key: 'search', label: ASK.stepSearch, startedAt: Date.now(), endedAt: null }],
              };
            }
            if (p.stage === 'generate') {
              const added = [];
              // a chat without the knowledge base has no search step and must not show "found 0"
              if (t.steps.some((s) => s.key === 'search')) {
                added.push({ key: 'found', label: ASK.stepFound(p.count ?? 0), startedAt: Date.now(), endedAt: Date.now() });
              }
              added.push({ key: 'generate', label: ASK.stepGenerate, startedAt: Date.now(), endedAt: null });
              return { ...t, steps: [...t.steps, ...added] };
            }
            return t;
          });
        },
        onSources: (s) => update(id, (t) => ({ ...t, sources: s })),
        onToken: (tok) => update(id, (t) => ({ ...t, answer: t.answer + tok })),
        onError: (m) => update(id, (t) => ({ ...t, error: String(m) })),
      };
      if (chatId) {
        await chatStream({ chatId, content: q, lang, ...handlers, onDone: (d) => onTurnDone?.(d) });
      } else {
        await askStream({ question: q, runId: runId ?? null, lang, ...handlers });
      }
    } catch (err) {
      if (err.name !== 'AbortError') {
        update(id, (t) => ({ ...t, error: err.message }));
      }
    } finally {
      update(id, (t) => ({ ...finishSteps(t), done: true }));
      setRunning(false);
    }
  };

  const newChat = () => {
    if (controllerRef.current) {
      controllerRef.current.abort();
    }
    setTurns([]);
    setRunning(false);
  };

  useEffect(() => {
    if (bodyRef.current) {
      bodyRef.current.scrollTop = bodyRef.current.scrollHeight;
    }
  }, [turns]);

  const showPlus = onNewChat !== undefined || turns.length > 0;

  return (
    <section className="chat" aria-label={ASK.title}>
      <div className="chat-head">
        <span className="chat-avatar" aria-hidden="true">✦</span>
        <strong>{ASK.title}</strong>
        <span className="chat-sub">{subtitle ?? ASK.sub}</span>
        <span className="chat-spacer" />
        {headExtra}
        {showPlus
          ? (
            <button
              type="button"
              className="chat-head-btn"
              onClick={onNewChat ?? newChat}
              title={ASK.newChat}
              aria-label={ASK.newChat}
            >
              ＋
            </button>
          )
          : null}
      </div>
      {runId ? <p className="chat-context">{ASK.context}</p> : null}
      <div className="chat-body" ref={bodyRef}>
        {turns.length === 0
          ? <div className="chat-hint">{ASK.hint}</div>
          : null}
        {turns.map((t) => (
          <div key={t.id} className="chat-turn rise">
            <div className="chat-user">{t.question}</div>
            {t.steps.length > 0
              ? (
                <ul className="chat-steps">
                  {t.steps.map((s) => (
                    <li
                      key={s.key}
                      className={
                        s.endedAt
                          ? 'chat-step chat-step-done'
                          : 'chat-step chat-step-run'
                      }
                    >
                      <span className="chat-step-mark" aria-hidden="true">
                        {s.endedAt ? '✓' : '▸'}
                      </span>
                      <span className="chat-step-label">
                        {s.label}
                        {s.endedAt ? '' : '…'}
                      </span>
                      {s.key !== 'found'
                        ? (
                          <span className="chat-step-time">
                            {ASK.seconds((s.endedAt ?? now) - s.startedAt)}
                          </span>
                        )
                        : null}
                    </li>
                  ))}
                </ul>
              )
              : null}
            {t.answer || !t.done
              ? (
                <div className="chat-agent">
                  <span className="chat-prompt" aria-hidden="true">›</span>
                  <div className="chat-answer" aria-live="polite">
                    {t.answer}
                    {!t.done
                      ? (
                        <span className="chat-cursor" aria-hidden="true">
                          ▍
                        </span>
                      )
                      : null}
                  </div>
                </div>
              )
              : null}
            {t.error
              ? <div className="chat-error" role="alert">{ASK.error}: {t.error}</div>
              : null}
            {t.sources.length > 0
              ? (
                <details className="chat-sources">
                  <summary>
                    <span className="chat-sources-mark" aria-hidden="true">
                      ▸
                    </span>
                    {ASK.sources(t.sources.length)}
                  </summary>
                  <ol className="chat-source-list">
                    {t.sources.map((s) => (
                      <li key={s.n} className="chat-source">
                        <div className="chat-source-head">
                          [{s.n}] {s.source}
                        </div>
                        <p className="chat-source-text">{s.text}</p>
                      </li>
                    ))}
                  </ol>
                </details>
              )
              : null}
          </div>
        ))}
      </div>
      <div
        className={running ? 'chat-strip chat-strip-on' : 'chat-strip'}
        aria-hidden="true"
      >
        {running ? <span className="chat-runner" /> : null}
      </div>
      <form className="chat-composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <textarea
          className="chat-input"
          rows={2}
          value={text}
          placeholder={ASK.placeholder}
          aria-label={ASK.placeholder}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            }
          }}
        />
        <button
          type="submit"
          className="chat-send"
          disabled={running || !text.trim()}
          aria-label={ASK.send}
          title={ASK.send}
        >
          ➤
        </button>
      </form>
    </section>
  );
}
