import { useState, useEffect, useCallback } from 'react';
import ChatList from '../components/ChatList.jsx';
import AskPanel, { turnsFromMessages } from '../components/AskPanel.jsx';
import KbPicker from '../components/KbPicker.jsx';
import { listChats, createChat, getChat, patchChat, deleteChat, listKbs } from '../api.js';
import { useI18n } from '../i18n.jsx';
import '../chats.css';

const STORAGE_KEY = 'kit.chat';

export default function ChatPage({ hasKb }) {
  const { t } = useI18n();
  const [chats, setChats] = useState([]);
  const [selected, setSelected] = useState(() => localStorage.getItem(STORAGE_KEY));
  const [turns, setTurns] = useState([]);
  const [chat, setChat] = useState(null);
  const [kbs, setKbs] = useState([]);

  const loadChats = useCallback(async () => {
    const r = await listChats();
    setChats(r.chats);
    return r.chats;
  }, []);

  // on mount: pick the stored chat, else the newest one, else create one; load KB list
  useEffect(() => {
    loadChats().then(async (list) => {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored && list.some((c) => c.id === stored)) setSelected(stored);
      else if (list.length) setSelected(list[0].id);
      else {
        const c = await createChat({});
        await loadChats();
        setSelected(c.id);
      }
    });
    if (hasKb) {
      listKbs().then((r) => setKbs(r.kbs)).catch(() => {});
    }
  }, [loadChats, hasKb]);

  useEffect(() => {
    if (!selected) return;
    localStorage.setItem(STORAGE_KEY, selected);
    getChat(selected).then((r) => {
      setChat(r.chat);
      setTurns(turnsFromMessages(r.messages));
    });
  }, [selected]);

  const handleNew = async () => {
    const c = await createChat({});
    await loadChats();
    setSelected(c.id);
  };

  const handleDelete = async (id) => {
    await deleteChat(id);
    const list = await loadChats();
    if (selected !== id) return;
    if (list.length) setSelected(list[0].id);
    else {
      const c = await createChat({});
      await loadChats();
      setSelected(c.id);
    }
  };

  // titles and order change after a turn; AskPanel already shows the answer
  const handleTurnDone = () => { loadChats(); };

  const headExtra = hasKb && chat ? (
    <KbPicker
      kbs={kbs}
      value={chat.kb_ids ?? []}
      onChange={async (ids) => setChat(await patchChat(chat.id, { kb_ids: ids }))}
    />
  ) : null;

  return (
    <div className="chat-page">
      <ChatList
        chats={chats}
        selected={selected}
        onSelect={setSelected}
        onNew={handleNew}
        onDelete={handleDelete}
      />
      {chat ? (
        <AskPanel
          chatId={chat.id}
          initialTurns={turns}
          onTurnDone={handleTurnDone}
          onNewChat={handleNew}
          headExtra={headExtra}
          subtitle={chat.kb_ids?.length ? undefined : t.chats.general}
        />
      ) : null}
    </div>
  );
}
