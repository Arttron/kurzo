export function fmt(v, locale = 'lt-LT') {
  if (v === null || v === undefined || v === '') return '—';
  const dec = (String(v).split('.')[1] || '').length;
  return Number(v).toLocaleString(locale, { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

export function signed(v, locale = 'lt-LT') {
  const n = Number(v);
  const s = fmt(v, locale);
  return n > 0 ? '+' + s : s;
}
