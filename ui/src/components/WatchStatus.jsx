import { useEffect, useState, useRef, useCallback } from 'react';
import { getKbWatch, scanKbWatch } from '../api.js';
import { useI18n } from '../i18n.jsx';

export default function WatchStatus({ kbId, onChanged }) {
  const { t, locale } = useI18n();
  const [s, setS] = useState(null);
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState(null);
  const [err, setErr] = useState(null);
  const prevLastScan = useRef(undefined);

  const load = useCallback(async () => {
    try {
      setS(await getKbWatch(kbId));
    } catch {
      // server restarting: keep the last known status until the next poll
    }
  }, [kbId]);

  useEffect(() => {
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [load]);

  useEffect(() => {
    // last_result only describes the latest scan; last_change survives later empty scans.
    if (s && prevLastScan.current !== undefined && s.last_change !== prevLastScan.current) {
      onChanged?.();
    }
    if (s) prevLastScan.current = s.last_change;
  }, [s, onChanged]);

  const doScan = async () => {
    setScanning(true);
    setErr(null);
    setResult(null);
    try {
      const r = await scanKbWatch(kbId);
      setResult(r);
      await load();
      onChanged?.();
    } catch (e) {
      setErr(e.message);
    } finally {
      setScanning(false);
    }
  };

  if (!s) return null;

  const errObj = result?.errors || s.last_result?.errors || {};
  const errEntries = Object.entries(errObj);

  return (
    <section className="kb-watch">
      <div className="kb-watch-head">
        <h2>{t.watch.title}</h2>
        <span className={'kb-watch-dot' + (s.running ? ' is-on' : '')} aria-hidden="true" />
        <span className="kb-watch-state">{s.running ? t.watch.running : t.watch.stopped} · {t.watch.files(s.files)}</span>
        <button type="button" className="btn" disabled={scanning} onClick={doScan}>{scanning ? t.watch.scanning : t.watch.scanNow}</button>
      </div>
      {s.paths.length ? (
        <ul className="kb-watch-paths">
          {s.paths.map(p => <li key={p}><code>{p}</code></li>)}
        </ul>
      ) : (
        <p className="kb-watch-meta">{t.watch.none}</p>
      )}
      <p className="kb-watch-meta">{t.watch.lastScan}: {s.last_scan ? new Date(s.last_scan * 1000).toLocaleString(locale) : t.watch.never}</p>
      {result ? <p className="kb-status" role="status">{t.watch.result(result.added.length, result.updated.length + result.reindexed_md.length, result.removed.length)}</p> : null}
      {errEntries.length ? <p className="error">{t.watch.errors}: {errEntries.map(([k]) => k).join(', ')}</p> : null}
      {s.last_error ? <p className="error">{s.last_error}</p> : null}
      {err ? <p className="error" role="alert">{err}</p> : null}
    </section>
  );
}
