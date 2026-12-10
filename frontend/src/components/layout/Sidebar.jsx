'use client';

import { useRouter } from 'next/navigation';
import { useChatHistory } from '../../store/ChatHistoryProvider';

export default function Sidebar() {
  const router = useRouter();
  const {
    conversations,
    activeConversationId,
    selectConversation,
    deleteConversation,
    startNewChat,
  } = useChatHistory();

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
              <div
                className={`history-item${activeConversationId === conversation.id ? ' active' : ''}`}
                key={conversation.id}
              >
                <button
                  aria-current={activeConversationId === conversation.id ? 'page' : undefined}
                  className="history-item-open"
                  onClick={() => {
                    selectConversation(conversation.id);
                    router.push('/assistant');
                  }}
                  title={conversation.title}
                  type="button"
                >
                  <span className="history-icon" aria-hidden="true">▢</span>
                  <span className="history-item-title">{conversation.title}</span>
                </button>
                <button
                  aria-label={`Delete conversation: ${conversation.title}`}
                  className="history-item-delete"
                  onClick={() => deleteConversation(conversation.id)}
                  title="Delete conversation"
                  type="button"
                >
                  <span aria-hidden="true">×</span>
                </button>
              </div>
            ))}
          </nav>
        ) : (
          <p className="empty-history">Your conversations will appear here.</p>
        )}
      </div>
    </aside>
  );
}
