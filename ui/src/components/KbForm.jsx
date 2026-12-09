import { useState } from 'react';
import { useI18n } from '../i18n.jsx';

const DEFAULTS = {
	name: '',
	description: '',
	ocr_langs: ['lit', 'eng', 'rus'],
	ocr_full_page: false,
	watch_paths: [],
	top_k: 6,
	rel_threshold: 0.2,
};

export default function KbForm({ initial, onSubmit, onCancel }) {
	const { t } = useI18n();
	const creating = !initial;

	const [name, setName] = useState(initial?.name ?? DEFAULTS.name);
	const [description, setDescription] = useState(initial?.description ?? DEFAULTS.description);
	const [ocrLangs, setOcrLangs] = useState(initial?.ocr_langs ?? [...DEFAULTS.ocr_langs]);
	const [fullPage, setFullPage] = useState(initial?.ocr_full_page ?? DEFAULTS.ocr_full_page);
	const [paths, setPaths] = useState(initial?.watch_paths ?? [...DEFAULTS.watch_paths]);
	const [topK, setTopK] = useState(initial?.top_k ?? DEFAULTS.top_k);
	const [threshold, setThreshold] = useState(initial?.rel_threshold ?? DEFAULTS.rel_threshold);

	const [error, setError] = useState('');
	const [saving, setSaving] = useState(false);

	const toggleLang = (lang) => {
		setOcrLangs((prev) => (prev.includes(lang) ? prev.filter((l) => l !== lang) : [...prev, lang]));
	};

	const addPath = () => setPaths((prev) => [...prev, '']);
	const removePath = (i) => setPaths((prev) => prev.filter((_, j) => j !== i));
	const updatePath = (i, val) => setPaths((prev) => prev.map((p, j) => (j === i ? val : p)));

	const handleSubmit = async (e) => {
		e.preventDefault();
		setError('');

		if (!name.trim()) {
			setError(t.kbs.nameRequired);
			return;
		}
		if (ocrLangs.length === 0) {
			setError(t.kbs.langRequired);
			return;
		}

		setSaving(true);
		try {
			await onSubmit({
				name: name.trim(),
				description,
				ocr_langs: ocrLangs,
				ocr_full_page: fullPage,
				watch_paths: paths.map((p) => p.trim()).filter(Boolean),
				top_k: Number(topK),
				rel_threshold: Number(threshold),
			});
		} catch (err) {
			setError(err.message);
		} finally {
			setSaving(false);
		}
	};

	return (
		<form className="kb-form" onSubmit={handleSubmit}>
			<h2>{creating ? t.kbs.new : t.kbs.edit}</h2>

			<label>
				{t.kbs.name}
				<input type="text" value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} autoFocus />
			</label>

			<label>
				{t.kbs.description}
				<textarea value={description} onChange={(e) => setDescription(e.target.value)} maxLength={500} rows={2} />
			</label>

			<fieldset>
				<legend>{t.kbs.ocrLangs}</legend>
				<div className="kb-form-row">
					{['lit', 'eng', 'rus'].map((lang) => (
						<label key={lang} className="kb-check">
							<input type="checkbox" checked={ocrLangs.includes(lang)} onChange={() => toggleLang(lang)} />
							{t.kbs.langs[lang]}
						</label>
					))}
				</div>
			</fieldset>

			<label className="kb-check">
				<input type="checkbox" checked={fullPage} onChange={(e) => setFullPage(e.target.checked)} />
				{t.kbs.fullPage}
			</label>

			<fieldset>
				<legend>{t.kbs.watch}</legend>
				{(
					<div className="kb-form-row" style={{ flexDirection: 'column', gap: 6 }}>
						{paths.map((p, i) => (
							<div className="kb-form-row" key={i}>
								<input type="text" value={p} onChange={(e) => updatePath(i, e.target.value)} placeholder={t.kbs.watchHint} />
								<button type="button" className="btn" onClick={() => removePath(i)}>{t.kbs.remove}</button>
							</div>
						))}
						<button type="button" className="btn" onClick={addPath}>+ {t.kbs.addFolder}</button>
					</div>
				)}
			</fieldset>

			<details>
				<summary>{t.kbs.advanced}</summary>
				<div className="kb-form-row" style={{ flexDirection: 'column', gap: 8 }}>
					<label>
						{t.kbs.topK}
						<input type="number" min={1} max={30} step={1} value={topK} onChange={(e) => setTopK(e.target.value)} />
					</label>
					<label>
						{t.kbs.threshold}
						<input type="number" min={0} max={1} step={0.05} value={threshold} onChange={(e) => setThreshold(e.target.value)} />
					</label>
				</div>
			</details>

			{error && <p className="error" role="alert">{error}</p>}

			<div className="kb-form-row">
				<button type="submit" className="btn btn-primary" disabled={saving}>
					{creating ? t.kbs.create : t.kbs.save}
				</button>
				<button type="button" className="btn" onClick={onCancel}>
					{t.kbs.cancel}
				</button>
			</div>
		</form>
	);
}
