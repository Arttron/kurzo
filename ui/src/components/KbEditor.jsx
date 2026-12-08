import { useState, useEffect } from 'react';
import { useI18n } from '../i18n.jsx';
import { getKbDoc, saveKbDoc } from '../api.js';

export default function KbEditor({ name, kbId, onClose, onSaved }) {
  const { t } = useI18n();
  const [text, setText] = useState('');
  const [orig, setOrig] = useState('');
  const [mode, setMode] = useState('view');
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const r = await getKbDoc(name, kbId);
        if (!cancelled) {
          setText(r.markdown);
          setOrig(r.markdown);
          setMode('view');
          setStatus(null);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) {
          setError(e.message);
        }
      }
    })();
    return () => { cancelled = true; };
  }, [name, kbId]);

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    try {
      const r = await saveKbDoc(name, text, kbId);
      setOrig(text);
      setMode('view');
      setStatus(t.kb.saved(r.chunks));
      onSaved();
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  const handleCancel = () => {
    setText(orig);
    setMode('view');
    setStatus(null);
  };

  return (
    <section className="kb-editor">
      <div className="kb-editor-head">
        <h2 className="kb-editor-title">{name}</h2>
        {mode === 'view' ? (
          <>
            <button type="button" className="btn btn-primary" onClick={() => setMode('edit')}>{t.kb.edit}</button>
            <button type="button" className="btn btn-ghost" onClick={onClose}>{t.kb.close}</button>
          </>
        ) : (
          <>
            <button type="button" className="btn btn-primary" disabled={saving || text === orig} onClick={handleSave}>
              {saving ? t.kb.saving : t.kb.save}
            </button>
            <button type="button" className="btn btn-ghost" onClick={handleCancel}>{t.kb.cancel}</button>
          </>
        )}
      </div>
      {mode === 'edit' && <p className="kb-hint">{t.kb.editorHint}</p>}
      {error ? <p className="error" role="alert">{t.ui.error}: {error}</p> : null}
      {status ? <p className="kb-status" role="status">{status}</p> : null}
      {mode === 'view' ? (
        <pre className="kb-md">{text}</pre>
      ) : (
        <textarea className="kb-textarea" value={text} onChange={(e) => setText(e.target.value)} rows={20} spellCheck={false} />
      )}
    </section>
  );
}
