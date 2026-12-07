import { useState, useRef } from 'react';
import '../ask.css';
import { askStream } from '../askStream.js';
import { ASK } from '../askStrings.js';

export default function AskPanel({ runId }) {
	const [question, setQuestion] = useState('');
	const [answer, setAnswer] = useState('');
	const [sources, setSources] = useState([]);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState(null);
	const controllerRef = useRef(null);

	const onSubmit = (e) => {
		e.preventDefault();
		const q = question.trim();
		if (!q || busy) return;

		if (controllerRef.current) {
			controllerRef.current.abort();
		}
		const controller = new AbortController();
		controllerRef.current = controller;

		setBusy(true);
		setError(null);
		setAnswer('');
		setSources([]);

		(async () => {
			try {
				await askStream({
					question: q,
					runId: runId ?? null,
					signal: controller.signal,
					onSources: (s) => setSources(s),
					onToken: (t) => setAnswer((a) => a + t),
					onError: (m) => setError(String(m)),
				});
			} catch (err) {
				if (err.name !== 'AbortError') {
					setError(err.message);
				}
			} finally {
				setBusy(false);
			}
		})();
	};

	return (
		<section className="ask">
			<h2>{ASK.title}</h2>
			{runId ? <p className="ask-context">{ASK.context}</p> : null}
			<form className="ask-form" onSubmit={onSubmit}>
				<input
					className="ask-input"
					type="text"
					value={question}
					onChange={(e) => setQuestion(e.target.value)}
					placeholder={ASK.placeholder}
					aria-label={ASK.title}
				/>
				<button
					type="submit"
					className="btn btn-primary"
					disabled={busy || !question.trim()}
				>
					{ASK.button}
				</button>
			</form>
			{busy && !answer ? <p className="ask-status" role="status">{ASK.searching}</p> : null}
			{error ? <p className="ask-error" role="alert">{ASK.error}: {error}</p> : null}
			{answer ? <div className="ask-answer" aria-live="polite">{answer}</div> : null}
			{sources.length > 0 ? (
				<>
					<h3>{ASK.sources}</h3>
					<ol className="ask-sources">
						{sources.map((s) => (
							<li key={s.n} className="ask-source">
								<div className="ask-source-head">[{s.n}] {s.source}</div>
								<p className="ask-source-text">{s.text}</p>
							</li>
						))}
					</ol>
				</>
			) : null}
		</section>
	);
}
