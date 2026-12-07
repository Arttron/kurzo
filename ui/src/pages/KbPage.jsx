import { useEffect, useState } from 'react';
import Dropzone from '../components/Dropzone.jsx';
import DocumentList from '../components/DocumentList.jsx';
import KbDocList from '../components/KbDocList.jsx';
import KbEditor from '../components/KbEditor.jsx';
import WatchStatus from '../components/WatchStatus.jsx';
import { uploadKbDocs, listKbDocs, deleteKbDoc } from '../api.js';
import { useI18n } from '../i18n.jsx';
import '../kb.css';

export default function KbPage() {
  const { t } = useI18n();
  const [docs, setDocs] = useState([]);
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [results, setResults] = useState(null);

  const load = async () => {
    try {
      const r = await listKbDocs();
      setDocs(r.documents);
    } catch (e) {
      setError(e.message);
    }
  };

  useEffect(() => { load(); }, []);

  const onIndex = async (files) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    setResults(null);
    try {
      const r = await uploadKbDocs(files);
      const res = r.documents;
      setResults(res);
      const ok = res.filter((d) => !d.error).length;
      setNotice(t.kb.uploaded(ok));
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (name) => {
    try {
      await deleteKbDoc(name);
      await load();
      if (selected === name) setSelected(null);
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <>
      <Dropzone onFiles={onIndex} accept=".pdf,.docx,.xlsx,.csv,.md,.txt,.png,.jpg,.jpeg,.tif,.tiff" hint={t.ui.dropHintSearch} statusText={t.ui.indexing} busy={busy} />
      <WatchStatus onChanged={load} />
      {error ? <p className="error" role="alert">{t.ui.error}: {error}</p> : null}
      {notice ? <p className="kb-status" role="status">{notice}</p> : null}
      {results && results.some((r) => r.error) ? <DocumentList documents={results.filter((r) => r.error)} /> : null}
      <div className="kb-layout">
        <KbDocList documents={docs} selected={selected} onSelect={setSelected} onDelete={handleDelete} />
        {selected ? <KbEditor name={selected} onClose={() => setSelected(null)} onSaved={load} /> : null}
      </div>
    </>
  );
}
