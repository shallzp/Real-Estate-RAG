'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useRouter } from 'next/navigation';
import { useChatHistory } from '../../store/ChatHistoryProvider';

export default function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { conversations, activeConversationId, selectConversation, startNewChat } =
    useChatHistory();

  function handleNewChat() {
    startNewChat();
    router.push('/assistant');
  }

  return (
    <aside className="sidebar">
      <button className="new-chat-button" onClick={handleNewChat} type="button">
        <span aria-hidden="true">＋</span>
        New chat
      </button>

      <div className="history-section">
        <p className="sidebar-label">Recent chats · saved in this browser</p>
        {conversations.length > 0 ? (
          <nav aria-label="Recent chat history" className="history-list">
            {conversations.map((conversation) => (
              <button
                className={`history-item${activeConversationId === conversation.id ? ' active' : ''}`}
                key={conversation.id}
                onClick={() => {
                  selectConversation(conversation.id);
                  router.push('/assistant');
                }}
                title={conversation.title}
                type="button"
              >
                <span className="history-icon" aria-hidden="true">▢</span>
                <span>{conversation.title}</span>
              </button>
            ))}
          </nav>
        ) : (
          <p className="empty-history">Your conversations will appear here.</p>
        )}
      </div>

      <nav aria-label="Workspace shortcuts" className="sidebar-footer">
        <Link className={pathname === '/assistant' ? 'active' : undefined} href="/assistant">
          <span aria-hidden="true">◉</span>
          Chat
        </Link>
        <Link className={pathname === '/knowledge-base' ? 'active' : undefined} href="/knowledge-base">
          <span aria-hidden="true">▤</span>
          Documents
        </Link>
      </nav>
    </aside>
  );
}
