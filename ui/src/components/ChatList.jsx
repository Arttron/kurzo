import { useState } from 'react';
import { useI18n } from '../i18n.jsx';

export default function ChatList({ chats, selected, onSelect, onNew, onDelete }) {
  const { t, locale } = useI18n();
  const [confirm, setConfirm] = useState(null);

  return (
    <aside className="chat-list">
      <div>
        <h2>{t.chats.title}</h2>
        <button type="button" className="btn btn-primary" onClick={onNew}>{t.chats.new}</button>
      </div>
      {chats.length === 0 ? (
        <p className="empty">{t.chats.empty}</p>
      ) : (
        <ul>
          {chats.map((c) => (
            <li key={c.id} className={'chat-list-item' + (selected === c.id ? ' is-active' : '')}>
              <button type="button" className="chat-list-open" onClick={() => onSelect(c.id)}>
                <span className="chat-list-title">{c.title || t.chats.untitled}</span>
                <span className="chat-list-meta">
                  {c.run_id ? t.chats.run + ' · ' : ''}
                  {c.channel ? c.channel + ' · ' : ''}
                  {new Date(c.updated * 1000).toLocaleString(locale)}
                </span>
              </button>
              <button
                type="button"
                className="btn btn-ghost chat-list-del"
                title={confirm === c.id ? t.chats.confirmDelete : undefined}
                onClick={() => {
                  if (confirm === c.id) {
                    setConfirm(null);
                    onDelete(c.id);
                  } else {
                    setConfirm(c.id);
                  }
                }}
              >
                {confirm === c.id ? t.chats.confirmDelete : t.chats.delete}
              </button>
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
