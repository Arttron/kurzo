import { useI18n, LangSwitch } from './i18n.jsx';
import { useRoute } from './route.js';
import AppNav from './components/AppNav.jsx';
import ChatPage from './pages/ChatPage.jsx';
import KbPage from './pages/KbPage.jsx';
import ReconcilePage from './pages/ReconcilePage.jsx';
import SettingsPage from './pages/SettingsPage.jsx';
import SystemSection from './components/settings/SystemSection.jsx';
import ModelsSection from './components/settings/ModelsSection.jsx';
import ChannelsSection from './components/settings/ChannelsSection.jsx';
import GeneralSection from './components/settings/GeneralSection.jsx';
import './nav.css';

const MODULES = __KIT_BUILD__.modules;
const HAS_CHAT = MODULES.chat.enabled;
const HAS_KB = MODULES.kb.enabled;
const HAS_RECONCILE = MODULES.reconcile.enabled;

export default function App() {
  const { t } = useI18n();

  const items = [];
  if (HAS_CHAT) items.push({ route: 'chat', icon: '💬', label: t.nav.chat });
  if (HAS_KB) items.push({ route: 'kb', icon: '📚', label: t.nav.kb });
  if (HAS_RECONCILE) items.push({ route: 'reconcile', icon: '🧾', label: t.nav.reconcile });
  items.push({ route: 'settings', icon: '⚙️', label: t.nav.settings });

  const defaultRoute = items.length > 0 ? items[0].route : 'reconcile';
  const route = useRoute(defaultRoute);
  const current = items.some((i) => i.route === route)
    ? route
    : (items.length > 0 ? items[0].route : null);

  const subtitle =
    HAS_RECONCILE && HAS_KB
      ? t.ui.subtitle
      : HAS_RECONCILE
        ? t.ui.subtitleReconcile
        : t.ui.subtitleSearch;

  return (
    <div className="app-shell">
      <AppNav items={items} current={current} />
      <main className="app">
        <header className="app-header">
          <div className="header-lang"><LangSwitch /></div>
          <h1>{items.find((i) => i.route === current)?.label ?? t.ui.title}</h1>
          <p className="subtitle">{subtitle}</p>
        </header>
        {current === 'chat' ? <ChatPage hasKb={HAS_KB} /> : null}
        {current === 'kb' ? <KbPage /> : null}
        {current === 'reconcile' ? <ReconcilePage hasKb={HAS_KB} hasChat={HAS_CHAT} /> : null}
        {current === 'settings' ? <SettingsPage sections={[{ key: 'models', label: t.settings.models, render: () => <ModelsSection /> }, ...(MODULES.channels?.enabled ? [{ key: 'channels', label: t.settings.channels, render: () => <ChannelsSection /> }] : []), { key: 'general', label: t.settings.general, render: () => <GeneralSection /> }, { key: 'system', label: t.settings.system, render: () => <SystemSection /> }]} /> : null}
      </main>
    </div>
  );
}
