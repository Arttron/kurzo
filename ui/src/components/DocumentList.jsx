import { UI, DOC_TYPES, label } from '../strings.js';

export default function DocumentList({ documents }) {
  if (!documents || documents.length === 0) return null;

  return (
    <section className="documents">
      <h2>{UI.documents}</h2>
      <ul className="doc-list">
        {documents.map((doc) => (
          <li key={doc.name} className="doc">
            <span className="doc-name">{doc.name}</span>
            <span className={`badge badge-${doc.type}`}>
              {label(DOC_TYPES, doc.type)}
            </span>
            {doc.error && <p className="doc-error">{UI.error}: {doc.error}</p>}
          </li>
        ))}
      </ul>
    </section>
  );
}
