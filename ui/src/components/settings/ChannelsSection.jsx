import { useEffect, useState } from 'react';
import { getChannels, getSettings, listKbs, putTelegramToken, deleteTelegramToken, newPairingCode, unpairTelegram, patchSettings } from '../../api.js';
import { useI18n } from '../../i18n.jsx';

export default function ChannelsSection() {
    const { t, locale } = useI18n();
    const [channels, setChannels] = useState(null);
    const [settings, setSettings] = useState(null);
    const [kbs, setKbs] = useState([]);
    const [error, setError] = useState(null);
    const [success, setSuccess] = useState(null);
    const [token, setToken] = useState('');
    const [pairing, setPairing] = useState(null);

    const load = async () => {
        setError(null);
        setSuccess(null);
        try {
            const [ch, st, kb] = await Promise.all([
                getChannels(),
                getSettings(),
                listKbs().catch(() => ({ kbs: [] })),
            ]);
            setChannels(ch);
            setSettings(st);
            setKbs(kb.kbs || []);
        } catch (e) {
            setError(e.message);
        }
    };

    useEffect(() => { load(); }, []);

    const tg = channels?.telegram;
    const hasChannelsModule = settings && 'channels.telegram.enabled' in (settings.values || {});

    if (!channels || !settings) {
        return error
            ? <p className="error" role="alert">{error}</p>
            : <p className="set-hint">{t.settings.loading}</p>;
    }

    if (!hasChannelsModule) {
        return <p className="set-hint">{t.settings.soon}</p>;
    }

    const tgEnabled = settings.values['channels.telegram.enabled'];
    const kbIds = (settings.values['channels.telegram.kb_ids'] || []);
    const quoteSources = settings.values['channels.telegram.quote_sources'];

    const toggleEnabled = async (checked) => {
        try {
            await patchSettings({ 'channels.telegram.enabled': checked });
            await load();
        } catch (e) {
            setError(e.message);
        }
    };

    const handleSaveToken = async () => {
        if (!token.trim()) return;
        setError(null);
        try {
            await putTelegramToken(token.trim());
            setToken('');
            setSuccess(t.settings.tgTokenSaved);
            await load();
        } catch (e) {
            setError(e.message);
        }
    };

    const handleRemoveToken = async () => {
        setError(null);
        try {
            await deleteTelegramToken();
            await load();
        } catch (e) {
            setError(e.message);
        }
    };

    const handlePairingCode = async () => {
        setError(null);
        try {
            const result = await newPairingCode();
            setPairing(result);
        } catch (e) {
            setError(e.message);
        }
    };

    const handleUnpair = async (chatId) => {
        setError(null);
        try {
            await unpairTelegram(chatId);
            await load();
        } catch (e) {
            setError(e.message);
        }
    };

    const handleKbToggle = async (kbId, checked) => {
        const newIds = checked
            ? [...kbIds, kbId]
            : kbIds.filter((id) => id !== kbId);
        try {
            await patchSettings({ 'channels.telegram.kb_ids': newIds });
            await load();
        } catch (e) {
            setError(e.message);
        }
    };

    const handleQuoteToggle = async (checked) => {
        try {
            await patchSettings({ 'channels.telegram.quote_sources': checked });
            await load();
        } catch (e) {
            setError(e.message);
        }
    };

    return (
        <div className="set-channels">
            <div className="set-provider">
                <h3>{t.settings.tgTitle}</h3>

                <label className="set-check">
                    <input type="checkbox" checked={!!tgEnabled} onChange={(e) => toggleEnabled(e.target.checked)} />
                    {t.settings.tgEnable}
                </label>

                {error && <p className="error" role="alert">{error}</p>}

                {tgEnabled && (
                    <>
                        <p>
                            {tg?.running && tg?.bot_username
                                ? t.settings.tgRunning(tg.bot_username)
                                : t.settings.tgStopped}
                        </p>
                        {tg?.last_error && <p className="error">{tg.last_error}</p>}

                        <label className="set-field">
                            {t.settings.tgToken}
                            <input
                                type="password"
                                autoComplete="off"
                                value={token}
                                placeholder={tg?.configured ? '••••••••' : '123456:ABC…'}
                                onChange={(e) => setToken(e.target.value)}
                            />
                        </label>

                        <div className="set-row">
                            <button type="button" className="btn btn-primary" onClick={handleSaveToken}>
                                {t.settings.save}
                            </button>
                            {success && <span>{success}</span>}
                        </div>

                        {tg?.configured && (
                            <div className="set-row">
                                <span className="set-hint">{t.settings.tgTokenSaved}</span>
                                <button type="button" className="btn" onClick={handleRemoveToken}>
                                    {t.settings.tgRemoveToken}
                                </button>
                            </div>
                        )}

                        {tg?.configured && (
                            <div className="set-row">
                                <button type="button" className="btn" onClick={handlePairingCode}>
                                    {t.settings.tgPair}
                                </button>
                            </div>
                        )}

                        {pairing && (
                            <div>
                                <p className="set-hint">
                                    {t.settings.tgPairHint(pairing.code)}
                                </p>
                                <p className="set-hint">
                                    <code>{pairing.code}</code>
                                </p>
                                <p className="set-hint">
                                    {t.settings.tgPairValid(
                                        new Date(pairing.expires * 1000).toLocaleTimeString(locale)
                                    )}
                                </p>
                            </div>
                        )}

                        <h4>{t.settings.tgPaired}</h4>
                        {!tg?.paired || tg.paired.length === 0 ? (
                            <p className="set-hint">{t.settings.tgNoPaired}</p>
                        ) : (
                            <ul>
                                {tg.paired.map((id) => (
                                    <li key={id}>
                                        {id}{' '}
                                        <button type="button" className="btn" onClick={() => handleUnpair(id)}>
                                            {t.settings.tgUnpair}
                                        </button>
                                    </li>
                                ))}
                            </ul>
                        )}

                        {kbs.length > 0 && (
                            <fieldset>
                                <legend>{t.settings.tgKbs}</legend>
                                {kbs.map((kb) => (
                                    <label key={kb.id} className="set-check">
                                        <input
                                            type="checkbox"
                                            checked={kbIds.includes(kb.id)}
                                            onChange={(e) => handleKbToggle(kb.id, e.target.checked)}
                                        />
                                        {kb.name}
                                    </label>
                                ))}
                            </fieldset>
                        )}

                        <label className="set-check">
                            <input type="checkbox" checked={!!quoteSources} onChange={(e) => handleQuoteToggle(e.target.checked)} />
                            {t.settings.tgQuote}
                        </label>
                    </>
                )}
            </div>

            <div className="set-row">
                <strong>{t.settings.whatsapp}</strong>
                <span className="set-badge">{t.settings.soon}</span>
            </div>

            <div className="set-row">
                <strong>{t.settings.viber}</strong>
                <span className="set-badge">{t.settings.soon}</span>
            </div>
        </div>
    );
}
