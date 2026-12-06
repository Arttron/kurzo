import { useState, useRef } from 'react';
import { UI } from '../strings.js';

export default function Dropzone({ onFiles, onDemo, busy }) {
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
      <h2 className="dropzone-title">{UI.dropTitle}</h2>
      <p className="dropzone-hint">{UI.dropHint}</p>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".xlsx,.csv,.pdf"
        className="visually-hidden"
        aria-label={UI.browse}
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
          {UI.browse}
        </button>
        <button
          type="button"
          className="btn btn-ghost"
          disabled={busy}
          onClick={onDemo}
        >
          {UI.demo}
        </button>
      </div>
      {busy && <p className="dropzone-status" role="status">{UI.running}</p>}
    </section>
  );
}
