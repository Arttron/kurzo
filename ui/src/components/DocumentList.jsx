import { useI18n, label } from '../i18n.jsx';

export default function DocumentList({ documents }) {
  const { t } = useI18n();
  if (!documents || documents.length === 0) return null;

  return (
    <section className="documents">
      <h2>{t.ui.documents}</h2>
      <ul className="doc-list">
        {documents.map((doc) => (
          <li key={doc.name} className="doc">
            <span className="doc-name">{doc.name}</span>
            {doc.type
              ? <span className={`badge badge-${doc.type}`}>
                  {label(t.docTypes, doc.type)}
                </span>
              : doc.chunks != null
                ? <span className="badge">{t.ui.chunks(doc.chunks)}</span>
                : null}
            {doc.error && <p className="doc-error">{t.ui.error}: {doc.error}</p>}
          </li>
        ))}
      </ul>
    </section>
  );
}
