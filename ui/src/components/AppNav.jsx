import { useI18n } from '../i18n.jsx';
import { LangSwitch } from '../i18n.jsx';

export default function AppNav({ items, current }) {
  const { t } = useI18n();

  return (
    <nav className="nav" aria-label={t.nav.menu}>
      <div className="nav-brand">{t.ui.title}</div>
      <ul className="nav-list">
        {items.map((it) => (
          <li key={it.route}>
            <a
              href={'#/' + it.route}
              className={it.route === current ? 'nav-item nav-on' : 'nav-item'}
              aria-current={it.route === current ? 'page' : undefined}
            >
              <span className="nav-icon" aria-hidden="true">{it.icon}</span>
              <span className="nav-label">{it.label}</span>
            </a>
          </li>
        ))}
      </ul>
      <div className="nav-foot">
        <LangSwitch />
      </div>
    </nav>
  );
}
