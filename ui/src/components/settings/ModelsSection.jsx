import { useEffect, useState } from 'react';
import { getProviders, startReindex } from '../../api.js';
import { useI18n } from '../../i18n.jsx';
import ProviderForm from './ProviderForm.jsx';

export default function ModelsSection() {
    const { t } = useI18n();
    const [data, setData] = useState(null);
    const [error, setError] = useState(null);
    const [reindexDone, setReindexDone] = useState(false);

    const load = async () => {
        setError(null);
        try {
            const result = await getProviders();
            setData(result);
        } catch (e) {
            setError(e.message);
        }
    };

    useEffect(() => { load(); }, []);

    // Poll while reindex is running
    useEffect(() => {
        if (!data?.reindex?.running) return;
        const id = setInterval(load, 2000);
        return () => clearInterval(id);
    }, data?.reindex?.running);

    const ri = data?.reindex;

    const handleSaved = () => {
        setReindexDone(false);
        load();
    };

    const handleReindex = async () => {
        try {
            await startReindex();
            setReindexDone(true);
            load();
        } catch (e) {
            setError(e.message);
        }
    };

    if (!data) {
        return <p className="set-hint">{t.settings.loading}</p>;
    }

    if (error) {
        return <p className="error" role="alert">{error}</p>;
    }

    const { kinds, default_urls: defaultUrls, allow_remote: allowRemote, roles } = data;

    return (
        <div>
            <ProviderForm role="chat" title={t.settings.roleChat} cfg={roles.chat}
                         kinds={kinds} defaultUrls={defaultUrls} allowRemote={allowRemote}
                         onSaved={handleSaved}
                         key={'chat' + JSON.stringify(roles.chat)} />

            <ProviderForm role="embed" title={t.settings.roleEmbed} cfg={roles.embed}
                         kinds={kinds} defaultUrls={defaultUrls} allowRemote={allowRemote}
                         onSaved={handleSaved}
                         key={'embed' + JSON.stringify(roles.embed)} />

            {/* Reindex block */}
            {ri && ri.running && (
                <p className="set-hint">{t.settings.reindexing(ri.done, ri.total)}</p>
            )}

            {ri && ri.needed && !ri.running && (
                <div className="set-row">
                    <p className="set-warn">{t.settings.reindexNeeded}</p>
                    <button type="button" className="btn btn-primary" onClick={handleReindex}>
                        {t.settings.reindex}
                    </button>
                </div>
            )}

            {ri && !ri.running && !ri.needed && !ri.error && reindexDone && (
                <p className="set-hint">{t.settings.reindexDone}</p>
            )}

            {ri && ri.error && (
                <p className="error" role="alert">{ri.error}</p>
            )}
        </div>
    );
}
