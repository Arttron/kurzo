import { fmt, signed } from '../format.js';
import { useI18n, label } from '../i18n.jsx';

export default function ResultCard({ result }) {
  const { t, locale } = useI18n();
  const { order_no, status, discrepancies } = result;

  return (
    <article className={`result result-${status}`}>
      <header className="result-head">
        <h3 className="result-title">{t.ui.order} {order_no}</h3>
        <span className={`status status-${status}`}>{label(t.statuses, status)}</span>
      </header>
      {discrepancies.length > 0 ? (
        <ul className="discrepancies">
          {discrepancies.map((d, index) => (
            <li className="discrepancy" key={index}>
              <p className="discrepancy-kind">
                {label(t.kinds, d.kind)}
                {d.line ? ` · ${d.line}` : ''}
              </p>
              {(d.expected != null || d.actual != null) ? (
                <dl className="evidence">
                  <div className="evidence-side evidence-expected">
                    <dt>{t.ui.expected}</dt>
                    <dd className="evidence-value">{fmt(d.expected, locale)}</dd>
                    {d.expected_source ? <dd className="evidence-source">{t.ui.source}: {d.expected_source}</dd> : null}
                  </div>
                  <div className="evidence-side evidence-actual">
                    <dt>{t.ui.actual}</dt>
                    <dd className="evidence-value">{fmt(d.actual, locale)}</dd>
                    {d.actual_source ? <dd className="evidence-source">{t.ui.source}: {d.actual_source}</dd> : null}
                  </div>
                </dl>
              ) : null}
              {d.difference != null ? (
                <p className="difference">
                  {t.ui.difference}: <strong>{signed(d.difference, locale)}</strong>
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </article>
  );
}
