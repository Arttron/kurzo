import { useState } from 'react';
import Dropzone from './components/Dropzone.jsx';
import DocumentList from './components/DocumentList.jsx';
import ResultCard from './components/ResultCard.jsx';
import AskPanel from './components/AskPanel.jsx';
import { runDemo, uploadFiles, indexFiles, csvUrl } from './api.js';
import { useI18n, LangSwitch } from './i18n.jsx';

const MODULES = __KIT_BUILD__.modules;
const HAS_RECONCILE = MODULES.reconcile.enabled;
const HAS_KB = MODULES.kb.enabled;

export default function App() {
	const { t } = useI18n();
	const [run, setRun] = useState(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState(null);
	const [docs, setDocs] = useState(null);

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

	const onIndex = async (files) => {
		setBusy(true);
		setError(null);
		try {
			const r = await indexFiles(files);
			setDocs((prev) => ({
				documents: [...(prev ? prev.documents : []), ...r.documents],
			}));
		} catch (e) {
			setError(e.message);
		} finally {
			setBusy(false);
		}
	};

	const subtitle =
		HAS_RECONCILE && HAS_KB
			? t.ui.subtitle
			: HAS_RECONCILE
				? t.ui.subtitleReconcile
				: t.ui.subtitleSearch;

	return (
		<main className="app">
			<header className="app-header">
				<div className="header-row">
					<h1>{t.ui.title}</h1>
					<LangSwitch />
				</div>
				<p className="subtitle">{subtitle}</p>
			</header>
			{HAS_RECONCILE ? (
				<>
					<Dropzone onFiles={onFiles} onDemo={onDemo} busy={busy} hint={t.ui.dropHint} statusText={t.ui.running} />
					{error ? <p className="error" role="alert">{t.ui.error}: {error}</p> : null}
					{run ? (<>
						<DocumentList documents={run.documents} />
						<section className="results">
							<div className="results-head">
								<h2>{t.ui.results}</h2>
								<a className="btn btn-ghost" href={csvUrl(run.id)} download>{t.ui.exportCsv}</a>
							</div>
							{run.results.length === 0 ? <p className="empty">{t.ui.noResults}</p> : run.results.map((r) => <ResultCard key={r.order_no} result={r} />)}
						</section>
					</>) : <p className="empty">{t.ui.noResults}</p>}
				</>
			) : (
				<>
					<Dropzone onFiles={onIndex} hint={t.ui.dropHintSearch} statusText={t.ui.indexing} busy={busy} />
					{error ? <p className="error" role="alert">{t.ui.error}: {error}</p> : null}
					{docs ? <DocumentList documents={docs.documents} /> : <p className="empty">{t.ui.noResultsSearch}</p>}
				</>
			)}
			{HAS_KB && <AskPanel runId={run ? run.id : null} />}
		</main>
	);
}
