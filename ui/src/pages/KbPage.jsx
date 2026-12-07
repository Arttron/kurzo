import { useState } from 'react';
import Dropzone from '../components/Dropzone.jsx';
import DocumentList from '../components/DocumentList.jsx';
import { indexFiles } from '../api.js';
import { useI18n } from '../i18n.jsx';

export default function KbPage() {
  const { t } = useI18n();
  const [docs, setDocs] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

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

  return (
    <>
      <Dropzone onFiles={onIndex} hint={t.ui.dropHintSearch} statusText={t.ui.indexing} busy={busy} />
      {error ? <p className="error" role="alert">{t.ui.error}: {error}</p> : null}
      {docs ? <DocumentList documents={docs.documents} /> : <p className="empty">{t.ui.noResultsSearch}</p>}
    </>
  );
}
