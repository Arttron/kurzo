export function fmt(v) {
  if (v === null || v === undefined || v === '') return '—';
  const dec = (String(v).split('.')[1] || '').length;
  return Number(v).toLocaleString('lt-LT', { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

export function signed(v) {
  const n = Number(v);
  const s = fmt(v);
  return n > 0 ? '+' + s : s;
}
