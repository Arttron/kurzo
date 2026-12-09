import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { DICT, LOCALES } from './locales.js';

const BUILD = typeof __KIT_BUILD__ !== 'undefined' ? __KIT_BUILD__ : null;
export const LANGS = BUILD ? BUILD.languages : ['lt', 'en', 'ru'];
const FALLBACK = BUILD ? BUILD.default_language : 'lt';

const LANG_NAMES = { lt: 'Lietuvių', en: 'English', ru: 'Русский' };

function initialLang() {
  try {
    const saved = localStorage.getItem('kit.lang');
    if (saved && LANGS.includes(saved)) return saved;
  } catch { /* storage unavailable */ }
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
    <select
      className="lang-select"
      value={lang}
      aria-label={t.ui.language}
      onChange={(e) => setLang(e.target.value)}
    >
      {languages.map((l) => (
        <option key={l} value={l}>{LANG_NAMES[l] ?? l.toUpperCase()}</option>
      ))}
    </select>
  );
}
