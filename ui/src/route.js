import { useState, useEffect } from 'react';

export function useRoute(defaultRoute) {
  const getHash = () => {
    const h = window.location.hash;
    if (h.startsWith('#/')) return h.slice(2);
    return '';
  };

  const [route, setRoute] = useState(() => getHash() || defaultRoute);

  useEffect(() => {
    const handler = () => setRoute(getHash() || defaultRoute);
    window.addEventListener('hashchange', handler);
    return () => window.removeEventListener('hashchange', handler);
  }, [defaultRoute]);

  return route;
}

export function go(route) {
  window.location.hash = '/' + route;
}
