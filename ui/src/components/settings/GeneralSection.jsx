import { useEffect, useState } from 'react';
import { getSettings, patchSettings, resetSettings } from '../../api.js';
import { useI18n } from '../../i18n.jsx';

const FIELDS = [
    { key: 'chat.history_turns', label: 'historyTurns', type: 'int', min: 0, max: 50 },
    { key: 'chat.kb_default', label: 'kbDefault', type: 'bool' },
    { key: 'kb.watch.interval_s', label: 'watchInterval', type: 'int', min: 2, max: 3600 },
    { key: 'reconcile.vat_rate', label: 'vatRate', type: 'float', min: 0, max: 1, step: 0.01 },
    { key: 'reconcile.tolerance', label: 'tolerance', type: 'float', min: 0, max: 100, step: 0.01 },
];

export default function GeneralSection() {
    const { t } = useI18n();
    const [data, setData] = useState(null);
    const [error, setError] = useState(null);
    const [savedKey, setSavedKey] = useState(null);

    useEffect(() => {
        getSettings().then(setData).catch((e) => setError(e.message));
    }, []);

    if (!data) {
        return error
            ? <p className="error" role="alert">{error}</p>
            : <p className="set-hint">{t.settings.loading}</p>;
    }

    const visible = FIELDS.filter((f) => f.key in data.values);

    const save = async (key, value) => {
        try {
            setData(await patchSettings({ [key]: value }));
            setSavedKey(key);
            setError(null);
        } catch (e) {
            setError(e.message);
        }
    };

    const handleReset = async (key) => {
        try {
            setData(await resetSettings([key]));
            setError(null);
        } catch (e) {
            setError(e.message);
        }
    };

    return (
        <div className="set-general">
            {error && <p className="error" role="alert">{error}</p>}
            {visible.map((field) => {
                const value = data.values[field.key];
                const isOverride = data.overrides && data.overrides.includes(field.key);
                const isSaved = savedKey === field.key;

                return (
                    <div className="set-row" key={field.key}>
                        {field.type === 'bool' ? (
                            <label className="set-check">
                                <input
                                    type="checkbox"
                                    checked={!!value}
                                    onChange={(e) => save(field.key, e.target.checked)}
                                />
                                {t.settings[field.label]}
                            </label>
                        ) : (
                            <label className="set-field">
                                {t.settings[field.label]}
                                <input
                                    type="number"
                                    min={field.min}
                                    max={field.max}
                                    step={field.step}
                                    defaultValue={value}
                                    key={field.key + value}
                                    onBlur={(e) => {
                                        const parsed = field.type === 'int'
                                            ? parseInt(e.target.value, 10)
                                            : parseFloat(e.target.value);
                                        if (!isNaN(parsed) && parsed !== value) {
                                            save(field.key, parsed);
                                        }
                                    }}
                                />
                            </label>
                        )}
                        {isOverride && (
                            <span className="set-hint">{t.settings.changed}</span>
                        )}
                        {isOverride && (
                            <button className="btn" onClick={() => handleReset(field.key)}>
                                {t.settings.resetOne}
                            </button>
                        )}
                        {isSaved && <span className="set-hint">{t.settings.saved}</span>}
                    </div>
                );
            })}
        </div>
    );
}
