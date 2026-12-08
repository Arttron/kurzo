import { useState, useEffect, useRef } from 'react';

export default function ItemMenu({ items, label }) {
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(null); // key of item awaiting confirm
  const wrapperRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    const handler = (e) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setOpen(false);
        setPending(null);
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
        setPending(null);
      }
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [open]);

  const handleSelect = (item) => {
    if (item.confirm && pending !== item.key) {
      setPending(item.key);
      return;
    }
    item.onSelect();
    setOpen(false);
    setPending(null);
  };

  return (
    <div className="item-menu" ref={wrapperRef} onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        className="item-menu-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={label}
        title={label}
        onClick={() => setOpen((v) => !v)}
      >
        ⋯
      </button>
      {open && (
        <ul className="item-menu-list" role="menu">
          {items.map((item) => (
            <li key={item.key} role="none">
              <button
                type="button"
                role="menuitem"
                className={'item-menu-item' + (item.danger ? ' is-danger' : '')}
                onClick={() => handleSelect(item)}
              >
                {pending === item.key ? item.confirm : item.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
