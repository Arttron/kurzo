import { useState } from 'react';
import { putProvider, putProviderKey, deleteProviderKey, testProvider } from '../../api.js';
import { useI18n } from '../../i18n.jsx';

const LOCAL_PATTERNS = /^(localhost|127\.\d{1,3}\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|.*\.local)$/i;

function isLocalUrl(str) {
    try {
        const h = new URL(str).hostname;
        return LOCAL_PATTERNS.test(h);
    } catch {
        return false;
    }
}

export default function ProviderForm({ role, title, cfg, kinds, defaultUrls, allowRemote, onSaved }) {
    const { t } = useI18n();

    const [kind, setKind] = useState(cfg.kind);
    const [url, setUrl] = useState(cfg.url);
    const [model, setModel] = useState(cfg.model);
    const [apiKey, setApiKey] = useState('');
    const [status, setStatus] = useState('');
    const [error, setError] = useState('');
    const [testResult, setTestResult] = useState(null);
    const [saving, setSaving] = useState(false);

    const handleKind = (next) => {
        const prev = kind;
        setKind(next);
        if (!url || url === (defaultUrls[prev] || '')) {
            setUrl(defaultUrls[next] || '');
        }
    };

    const handleTest = async () => {
        setError('');
        setStatus('');
        try {
            const r = await testProvider(role, { kind, url, model, ...(apiKey ? { api_key: apiKey } : {}) });
            setTestResult(r);
            if (r.ok) {
                let msg = t.settings.testOk(r.models ? r.models.length : 0);
                if (r.model_found === false && model) msg += ' · ' + t.settings.modelMissing;
                setStatus(msg);
            } else {
                setError(r.error || 'Test failed');
            }
        } catch (e) {
            setError(e.message);
        }
    };

    const handleRemoveKey = async () => {
        try {
            await deleteProviderKey(role);
            onSaved();
        } catch (e) {
            setError(e.message);
        }
    };

    const handleSave = async (e) => {
        e.preventDefault();
        setError('');
        setStatus('');
        setSaving(true);
        try {
            const r = await putProvider(role, { kind, url, model });
            if (apiKey) {
                await putProviderKey(role, apiKey);
            }
            setApiKey('');
            setStatus(t.settings.saved);
            onSaved(r);
        } catch (err) {
            setError(err.message);
        } finally {
            setSaving(false);
        }
    };

    const showKey = kind !== 'ollama';
    const remote = !isLocalUrl(url);

    return (
        <form className="set-provider" onSubmit={handleSave}>
            <h3>{title}</h3>

            <label className="set-field">
                {t.settings.provider}
                <select value={kind} onChange={(e) => handleKind(e.target.value)}>
                    {kinds.map((k) => (
                        <option key={k} value={k}>{t.settings.kinds[k]}</option>
                    ))}
                </select>
            </label>

            <label className="set-field">
                {t.settings.url}
                <input type="url" value={url} onChange={(e) => setUrl(e.target.value)}
                       placeholder={defaultUrls[kind] || 'https://…'} />
            </label>

            <label className="set-field">
                {t.settings.model}
                <input list={`models-${role}`} value={model} onChange={(e) => setModel(e.target.value)} />
                <datalist id={`models-${role}`}>
                    {(testResult?.models || []).map((m) => (
                        <option key={m} value={m} />
                    ))}
                </datalist>
            </label>

            {showKey && (
                <div className="set-field">
                    <label htmlFor={`key-${role}`}>{t.settings.apiKey}</label>
                    <div className="set-row">
                        <input id={`key-${role}`} type="password" autoComplete="off" value={apiKey}
                               onChange={(e) => setApiKey(e.target.value)}
                               placeholder={cfg.has_key ? '••••••••' : ''}
                               style={{ flex: 1 }} />
                        <span className="set-hint">{cfg.has_key ? t.settings.keySaved : t.settings.keyNone}</span>
                        {cfg.has_key && (
                            <button type="button" className="btn" onClick={handleRemoveKey}>{t.settings.removeKey}</button>
                        )}
                    </div>
                </div>
            )}

            {remote && (
                <p className="set-warn">{allowRemote ? t.settings.remoteWarn : t.settings.remoteOff}</p>
            )}

            <div className="set-row">
                <button type="submit" className="btn btn-primary" disabled={saving}>{t.settings.save}</button>
                <button type="button" className="btn" onClick={handleTest}>{t.settings.test}</button>
            </div>

            {status && <p className="set-hint">{status}</p>}
            {error && <p className="error" role="alert">{error}</p>}
        </form>
    );
}
