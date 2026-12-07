import { useState } from 'react';
import Dropzone from '../components/Dropzone.jsx';
import DocumentList from '../components/DocumentList.jsx';
import ResultCard from '../components/ResultCard.jsx';
import AskPanel from '../components/AskPanel.jsx';
import { runDemo, uploadFiles, csvUrl } from '../api.js';
import { useI18n } from '../i18n.jsx';

export default function ReconcilePage({ hasKb }) {
  const { t } = useI18n();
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
      {hasKb ? <AskPanel runId={run ? run.id : null} /> : null}
    </>
  );
}
