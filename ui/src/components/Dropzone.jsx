import { useState, useRef } from 'react';
import { useI18n } from '../i18n.jsx';

export default function Dropzone({ onFiles, onDemo, busy, hint, statusText, accept = ".xlsx,.csv,.pdf" }) {
  const { t } = useI18n();
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef(null);

  return (
    <section
      className={'dropzone' + (dragging ? ' dragging' : '')}
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        const files = Array.from(e.dataTransfer.files);
        if (busy || files.length === 0) return;
        onFiles(files);
      }}
    >
      <h2 className="dropzone-title">{t.ui.dropTitle}</h2>
      <p className="dropzone-hint">{hint ?? t.ui.dropHint}</p>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={accept}
        className="visually-hidden"
        aria-label={t.ui.browse}
        onChange={(e) => {
          const files = Array.from(e.target.files);
          if (files.length === 0) return;
          onFiles(files);
          e.target.value = '';
        }}
      />
      <div className="dropzone-actions">
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy}
          onClick={() => inputRef.current.click()}
        >
          {t.ui.browse}
        </button>
        {onDemo && (
          <button
            type="button"
            className="btn btn-ghost"
            disabled={busy}
            onClick={onDemo}
          >
            {t.ui.demo}
          </button>
        )}
      </div>
      {busy && <p className="dropzone-status" role="status">{statusText ?? t.ui.running}</p>}
    </section>
  );
}
