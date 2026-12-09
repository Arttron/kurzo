import { useEffect, useState } from 'react';
import Dropzone from '../components/Dropzone.jsx';
import DocumentList from '../components/DocumentList.jsx';
import KbDocList from '../components/KbDocList.jsx';
import KbEditor from '../components/KbEditor.jsx';
import KbList from '../components/KbList.jsx';
import KbForm from '../components/KbForm.jsx';
import WatchStatus from '../components/WatchStatus.jsx';
import {
  listKbs,
  createKb,
  patchKb,
  deleteKb,
  uploadKbDocs,
  listKbDocs,
  deleteKbDoc,
} from '../api.js';
import { useI18n } from '../i18n.jsx';
import '../kb.css';

const KB_STORAGE_KEY = 'kit.kb';

export default function KbPage() {
  const { t } = useI18n();

  const [kbs, setKbs] = useState([]);
  const [kbId, setKbId] = useState(null);
  const [form, setForm] = useState(null);
  const [docs, setDocs] = useState([]);
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [results, setResults] = useState(null);

  const current = kbs.find((k) => k.id === kbId) ?? null;

  /* ── KB registry ─────────────────────────────────────────── */

  const loadKbs = async () => {
    try {
      const r = await listKbs();
      const list = r.kbs;
      setKbs(list);
      const ids = new Set(list.map((k) => k.id));

      // Pick a KB if none selected or current no longer exists
      if (!kbId || !ids.has(kbId)) {
        const stored = localStorage.getItem(KB_STORAGE_KEY);
        let next = null;
        if (stored && ids.has(stored)) {
          next = stored;
        } else if (ids.has('main')) {
          next = 'main';
        } else if (list.length > 0) {
          next = list[0].id;
        }
        if (next !== null) {
          setKbId(next);
          localStorage.setItem(KB_STORAGE_KEY, next);
        }
      }
    } catch (e) {
      setError(e.message);
    }
  };

  // Persist kbId to localStorage whenever it changes
  useEffect(() => {
    if (kbId != null) {
      localStorage.setItem(KB_STORAGE_KEY, kbId);
    }
  }, [kbId]);

  /* ── Documents ───────────────────────────────────────────── */

  const loadDocs = async () => {
    if (!kbId) return;
    try {
      const r = await listKbDocs(kbId);
      setDocs(r.documents);
    } catch (e) {
      setError(e.message);
    }
  };

  // Reload docs on kbId change; reset derived state
  useEffect(() => {
    loadDocs();
    setSelected(null);
    setResults(null);
  }, [kbId]);

  // Initial load of KB list
  useEffect(() => {
    loadKbs();
  }, []);

  /* ── Upload / delete docs ────────────────────────────────── */

  const onIndex = async (files) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    setResults(null);
    try {
      const r = await uploadKbDocs(files, kbId);
      const res = r.documents;
      setResults(res);
      const ok = res.filter((d) => !d.error).length;
      setNotice(t.kb.uploaded(ok));
      await loadDocs();
      await loadKbs();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteDoc = async (name) => {
    try {
      await deleteKbDoc(name, kbId);
      await loadDocs();
      await loadKbs();
      if (selected === name) setSelected(null);
    } catch (e) {
      setError(e.message);
    }
  };

  /* ── KB CRUD ─────────────────────────────────────────────── */

  const handleSubmitKb = async (params) => {
    if (!form) return;
    if (form.mode === 'create') {
      const kb = await createKb(params);
      await loadKbs();
      setKbId(kb.id);
    } else {
      await patchKb(form.kb.id, params);
      await loadKbs();
    }
    setForm(null);
  };

  const handleDeleteKb = async (kb) => {
    try {
      await deleteKb(kb.id);
      if (kb.id === kbId) {
        setKbId('main');
      }
      await loadKbs();
    } catch (e) {
      setError(e.message);
    }
  };

  return (
    <div className="kbs-page">
      <KbList
        kbs={kbs}
        selected={kbId}
        onSelect={(id) => {
          setKbId(id);
          setForm(null);
        }}
        onNew={() => setForm({ mode: 'create' })}
        onEdit={(kb) => setForm({ mode: 'edit', kb })}
        onDelete={handleDeleteKb}
      />
      <section className="kbs-main">
        {form ? (
          <KbForm
            key={form.mode === 'edit' ? form.kb.id : 'new'}
            initial={form.mode === 'edit' ? form.kb : null}
            onSubmit={handleSubmitKb}
            onCancel={() => setForm(null)}
          />
        ) : current ? (
          <>
            <div className="kbs-head">
              <h2>{current.name}</h2>
              {current.description ? (
                <p className="kb-hint">{current.description}</p>
              ) : null}
            </div>
            <Dropzone
              onFiles={onIndex}
              accept=".pdf,.docx,.xlsx,.csv,.md,.txt,.png,.jpg,.jpeg,.tif,.tiff"
              hint={t.ui.dropHintSearch}
              statusText={t.ui.indexing}
              busy={busy}
            />
            <WatchStatus key={kbId} kbId={kbId} onChanged={() => { loadDocs(); loadKbs(); }} />
            {error ? <p className="error" role="alert">{t.ui.error}: {error}</p> : null}
            {notice ? <p className="kb-status" role="status">{notice}</p> : null}
            {results && results.some((r) => r.error) ? (
              <DocumentList documents={results.filter((r) => r.error)} />
            ) : null}
            <div className="kb-layout">
              <KbDocList
                documents={docs}
                selected={selected}
                onSelect={setSelected}
                onDelete={handleDeleteDoc}
              />
              {selected ? (
                <KbEditor
                  name={selected}
                  kbId={kbId}
                  onClose={() => setSelected(null)}
                  onSaved={loadDocs}
                />
              ) : null}
            </div>
          </>
        ) : null}
      </section>
    </div>
  );
}
