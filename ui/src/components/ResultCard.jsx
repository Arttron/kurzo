import { fmt, signed } from '../format.js';
import { UI, STATUSES, KINDS, label } from '../strings.js';

export default function ResultCard({ result }) {
  const { order_no, status, discrepancies } = result;

  return (
    <article className={`result result-${status}`}>
      <header className="result-head">
        <h3 className="result-title">{UI.order} {order_no}</h3>
        <span className={`status status-${status}`}>{label(STATUSES, status)}</span>
      </header>
      {discrepancies.length > 0 ? (
        <ul className="discrepancies">
          {discrepancies.map((d, index) => (
            <li className="discrepancy" key={index}>
              <p className="discrepancy-kind">
                {label(KINDS, d.kind)}
                {d.line ? ` · ${d.line}` : ''}
              </p>
              {(d.expected != null || d.actual != null) ? (
                <dl className="evidence">
                  <div className="evidence-side evidence-expected">
                    <dt>{UI.expected}</dt>
                    <dd className="evidence-value">{fmt(d.expected)}</dd>
                    {d.expected_source ? <dd className="evidence-source">{UI.source}: {d.expected_source}</dd> : null}
                  </div>
                  <div className="evidence-side evidence-actual">
                    <dt>{UI.actual}</dt>
                    <dd className="evidence-value">{fmt(d.actual)}</dd>
                    {d.actual_source ? <dd className="evidence-source">{UI.source}: {d.actual_source}</dd> : null}
                  </div>
                </dl>
              ) : null}
              {d.difference != null ? (
                <p className="difference">
                  {UI.difference}: <strong>{signed(d.difference)}</strong>
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </article>
  );
}
