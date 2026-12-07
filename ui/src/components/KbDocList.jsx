import { useState } from 'react';
import { useI18n } from '../i18n.jsx';

export default function KbDocList({ documents, selected, onSelect, onDelete }) {
  const { t, locale } = useI18n();
  const [confirm, setConfirm] = useState(null);

  return (
    <section className="kb-docs">
      <h2>{t.kb.title}</h2>
      {documents.length === 0 ? (
        <p className="empty">{t.kb.empty}</p>
      ) : (
        <ul className="kb-list">
          {documents.map((doc) => (
            <li key={doc.name} className={'kb-item' + (selected === doc.name ? ' is-active' : '')}>
              <button type="button" className="kb-open" onClick={() => onSelect(doc.name)}>
                <span className="kb-name">{doc.name}</span>
                <span className="kb-meta">
                  {t.kb.updated} {new Date(doc.updated * 1000).toLocaleString(locale)} · {doc.has_original ? t.kb.original : t.kb.mdOnly}
                </span>
              </button>
              <button
                type="button"
                className="btn btn-ghost kb-del"
                title={confirm === doc.name ? t.kb.confirmDeleteHint : undefined}
                onClick={() => {
                  if (confirm === doc.name) {
                    setConfirm(null);
                    onDelete(doc.name);
                  } else {
                    setConfirm(doc.name);
                  }
                }}
              >
                {confirm === doc.name ? t.kb.confirmDelete : t.kb.delete}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
