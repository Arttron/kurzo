import { useState } from 'react';
import Dropzone from './components/Dropzone.jsx';
import DocumentList from './components/DocumentList.jsx';
import ResultCard from './components/ResultCard.jsx';
import AskPanel from './components/AskPanel.jsx';
import { runDemo, uploadFiles, csvUrl } from './api.js';
import { UI } from './strings.js';

export default function App() {
	const [run, setRun] = useState(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState(null);

	const start = async (action) => {
		setBusy(true);
		setError(null);
		try {
			setRun(await action());
		} catch (e) {
			setError(e.message);
		} finally {
			setBusy(false);
		}
	};

	const onFiles = (files) => start(() => uploadFiles(files));
	const onDemo = () => start(runDemo);

	return (
		<main className="app">
			<header className="app-header">
				<h1>{UI.title}</h1>
				<p className="subtitle">{UI.subtitle}</p>
			</header>
			<Dropzone onFiles={onFiles} onDemo={onDemo} busy={busy} />
			{error ? <p className="error" role="alert">{UI.error}: {error}</p> : null}
			{run ? (<>
				<DocumentList documents={run.documents} />
				<section className="results">
					<div className="results-head">
						<h2>{UI.results}</h2>
						<a className="btn btn-ghost" href={csvUrl(run.id)} download>{UI.exportCsv}</a>
					</div>
					{run.results.length === 0 ? <p className="empty">{UI.noResults}</p> : run.results.map((r) => <ResultCard key={r.order_no} result={r} />)}
				</section>
			</>) : <p className="empty">{UI.noResults}</p>}
			<AskPanel runId={run ? run.id : null} />
		</main>
	);
}
