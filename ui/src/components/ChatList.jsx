import { useI18n } from '../i18n.jsx';
import ItemMenu from './ItemMenu.jsx';

export default function ChatList({ chats, selected, onSelect, onNew, onDelete }) {
  const { t, locale } = useI18n();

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
              <ItemMenu
                label={t.chats.actions}
                items={[{
                  key: 'delete',
                  label: t.chats.delete,
                  confirm: t.chats.confirmDelete,
                  danger: true,
                  onSelect: () => onDelete(c.id),
                }]}
              />
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
