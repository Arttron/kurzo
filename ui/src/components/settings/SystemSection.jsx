import { useEffect, useState } from 'react';
import { getSystem } from '../../api.js';
import { useI18n } from '../../i18n.jsx';

function fmtSize(bytes) {
	if (bytes == null || bytes <= 0) return '—';
	if (bytes >= 1024 * 1024 * 1024) return (bytes / (1024 * 1024 * 1024)).toFixed(1) + ' GB';
	if (bytes >= 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
	return '—';
}

export default function SystemSection() {
	const { t } = useI18n();
	const [data, setData] = useState(null);
	const [error, setError] = useState(null);
	const [loading, setLoading] = useState(false);

	const load = async () => {
		setLoading(true);
		setError(null);
		try {
			const result = await getSystem();
			setData(result);
		} catch (e) {
			setError(e.message);
		} finally {
			setLoading(false);
		}
	};

	useEffect(() => { load(); }, []);

	if (loading && data === null) {
		return <p className="set-hint">{t.settings.loading}</p>;
	}

	if (error) {
		return <p className="error" role="alert">{error}</p>;
	}

	if (!data) return null;

	return (
		<div>
			<div className="set-row" style={{ marginBottom: 16 }}>
				<button className="btn" onClick={load}>{t.settings.refresh}</button>
			</div>
			<dl className="set-dl">
				<dt>{t.settings.sysVersion}</dt>
				<dd>{data.kit_version ?? '—'}</dd>
				<dt>{t.settings.sysDataDir}</dt>
				<dd><code>{data.data_dir ?? '—'}</code></dd>
				<dt>Ollama</dt>
				<dd>{(data.ollama?.url ?? '—')} · {(data.ollama?.version ?? '—')}</dd>
				<dt>Tesseract</dt>
				<dd>{data.tesseract ?? '—'}</dd>
			</dl>

			<h3>{t.settings.sysModels}</h3>
			<table className="set-table">
				<thead>
					<tr><th>{t.settings.colKind}</th><th>{t.settings.colName}</th><th>{t.settings.colStatus}</th><th>{t.settings.colSize}</th></tr>
				</thead>
				<tbody>
					{(data.models ?? []).map((m, i) => (
						<tr key={i}>
							<td>{m.kind ?? ''}</td>
							<td>{m.name}</td>
							<td><span className={'set-badge ' + (m.present ? 'is-ok' : 'is-bad')}>
								{m.present ? t.settings.present : t.settings.missing}
							</span></td>
							<td>{fmtSize(m.size)}</td>
						</tr>
					))}
				</tbody>
			</table>

			<h3>{t.settings.sysPackages}</h3>
			<table className="set-table">
				<thead>
					<tr><th>{t.settings.colName}</th><th>{t.settings.colVersion}</th></tr>
				</thead>
				<tbody>
					{(data.packages ?? []).map((p, i) => (
						<tr key={i}>
							<td>{p.name}</td>
							<td>{p.version ?? '—'}</td>
						</tr>
					))}
				</tbody>
			</table>

			<h3>{t.settings.sysChecks}</h3>
			<table className="set-table">
				<thead>
					<tr><th>{t.settings.colName}</th><th>{t.settings.colStatus}</th></tr>
				</thead>
				<tbody>
					{(data.checks ?? []).map((c, i) => (
						<tr key={i}>
							<td>{c.name}</td>
							<td><span className={'set-badge ' + (c.ok ? 'is-ok' : 'is-bad')}>
								{c.ok ? t.settings.ok : t.settings.fail}
							</span></td>
						</tr>
					))}
				</tbody>
			</table>
		</div>
	);
}
