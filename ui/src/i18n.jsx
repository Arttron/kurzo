import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { DICT, LOCALES } from './locales.js';

const BUILD = typeof __KIT_BUILD__ !== 'undefined' ? __KIT_BUILD__ : null;
export const LANGS = BUILD ? BUILD.languages : ['lt', 'en', 'ru'];
const FALLBACK = BUILD ? BUILD.default_language : 'lt';

function initialLang() {
  try {
    const saved = localStorage.getItem('kit.lang');
    if (saved && LANGS.includes(saved)) return saved;
  } catch { /* storage unavailable */ }
  const browser = navigator.language.toLowerCase().slice(0, 2);
  if (LANGS.includes(browser)) return browser;
  return FALLBACK;
}

export function label(map, key) {
  return map[key] ?? key;
}

const I18n = createContext(null);

export function LangProvider({ children }) {
  const [lang, setLang] = useState(initialLang);

  useEffect(() => {
    document.documentElement.lang = lang;
    try {
      localStorage.setItem('kit.lang', lang);
    } catch { /* storage unavailable */ }
  }, [lang]);

  const value = useMemo(
    () => ({ lang, setLang, t: DICT[lang], locale: LOCALES[lang], languages: LANGS }),
    [lang],
  );

  return <I18n.Provider value={value}>{children}</I18n.Provider>;
}

export function useI18n() {
  return useContext(I18n);
}

export function LangSwitch() {
  const { lang, setLang, t, languages } = useI18n();
  if (languages.length < 2) return null;
  return (
    <div className="lang-switch" role="group" aria-label={t.ui.language}>
      {languages.map((l) => (
        <button
          key={l}
          type="button"
          className={l === lang ? 'lang-btn lang-on' : 'lang-btn'}
          aria-pressed={l === lang}
          onClick={() => setLang(l)}
        >
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
