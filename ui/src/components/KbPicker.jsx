import { useState, useEffect, useRef } from 'react';
import { useI18n } from '../i18n.jsx';

export default function KbPicker({ kbs, value, onChange }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const wrapperRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    const handler = (e) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const handler = (e) => {
      if (e.key === 'Escape') {
        setOpen(false);
      }
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [open]);

  const toggle = (kbId) => {
    const on = new Set(value);
    if (on.has(kbId)) on.delete(kbId); else on.add(kbId);
    onChange(kbs.map((kb) => kb.id).filter((id) => on.has(id)));  // keep the list order
  };

  const label =
    value.length === 0
      ? t.chats.noKb
      : value.length === 1
        ? (kbs.find((kb) => kb.id === value[0])?.name ?? '')
        : t.chats.kbCount(value.length);

  return (
    <div className="kb-picker" ref={wrapperRef}>
      <button
        type="button"
        className="kb-picker-btn"
        aria-haspopup="true"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        📚 {label}
      </button>
      {open && (
        <div className="kb-picker-menu" role="menu">
          {kbs.map((kb) => (
            <label key={kb.id} className="kb-picker-item">
              <input
                type="checkbox"
                checked={value.includes(kb.id)}
                onChange={() => toggle(kb.id)}
              />
              <span>{kb.name}</span>
              <span className="kb-picker-meta">{kb.doc_count ?? 0}</span>
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
