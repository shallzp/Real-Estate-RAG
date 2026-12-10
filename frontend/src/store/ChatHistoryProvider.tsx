'use client';

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { isChatSource } from '../services/api/contracts';
import type { ChatResponse, ChatSource } from '../services/api/types';

type ChatMessage = {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources?: ChatSource[];
  status?: ChatResponse['status'] | 'error';
};

type Conversation = {
  id: string;
  title: string;
  updatedAt: string;
  messages: ChatMessage[];
};

type StoredConversation = Conversation & { datasetId?: string | null };

type StoredHistory = {
  conversations: StoredConversation[];
  activeConversationId: string | null;
};

type ChatHistoryContextValue = {
  conversations: Conversation[];
  activeConversation: Conversation | null;
  activeConversationId: string | null;
  addUserMessage: (content: string) => string;
  addAssistantMessage: (conversationId: string, response: ChatResponse) => void;
  selectConversation: (id: string) => void;
  deleteConversation: (id: string) => void;
  startNewChat: () => void;
};

const STORAGE_KEY = 'real-estate-rag-chat-history';
const ChatHistoryContext = createContext<ChatHistoryContextValue | null>(null);

function isConversationList(value: unknown): value is StoredConversation[] {
  return Array.isArray(value) && value.every((conversation) =>
    conversation &&
    typeof conversation.id === 'string' &&
    typeof conversation.title === 'string' &&
    typeof conversation.updatedAt === 'string' &&
    ('datasetId' in conversation
      ? typeof conversation.datasetId === 'string' || conversation.datasetId === null
      : true) &&
    Array.isArray(conversation.messages) &&
    conversation.messages.every((message: unknown) =>
      message &&
      typeof message === 'object' &&
      'id' in message &&
      typeof message.id === 'string' &&
      'role' in message &&
      (message.role === 'user' || message.role === 'assistant') &&
      'content' in message &&
      typeof message.content === 'string' &&
      (!('status' in message) ||
        message.status === 'success' ||
        message.status === 'insufficient_information' ||
        message.status === 'insufficient_context' ||
        message.status === 'invalid_citations' ||
        message.status === 'error') &&
      (!('sources' in message) ||
        (Array.isArray(message.sources) && message.sources.every(isChatSource)))
    )
  );
}

function isStoredHistory(value: unknown): value is StoredHistory {
  if (!value || typeof value !== 'object' || !('conversations' in value)) {
    return false;
  }

  const activeConversationId =
    'activeConversationId' in value ? value.activeConversationId : null;

  return isConversationList(value.conversations) &&
    (typeof activeConversationId === 'string' || activeConversationId === null);
}

export default function ChatHistoryProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    null,
  );
  const [isLoaded, setIsLoaded] = useState(false);

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      if (stored) {
        const parsed: unknown = JSON.parse(stored);
        if (isStoredHistory(parsed)) {
          setConversations(
            parsed.conversations.map(
              ({ datasetId: _legacyDatasetId, ...conversation }) => conversation,
            ),
          );
          if (parsed.conversations.some(({ id }) => id === parsed.activeConversationId)) {
            setActiveConversationId(parsed.activeConversationId);
          }
        } else {
          console.error('Saved chat history has an unexpected format.');
        }
      }
    } catch (error) {
      console.error('Unable to load saved chat history.', error);
    }

    setIsLoaded(true);
  }, []);

  useEffect(() => {
    if (!isLoaded) return;

    try {
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ conversations, activeConversationId }),
      );
    } catch (error) {
      console.error('Unable to save chat history.', error);
    }
  }, [activeConversationId, conversations, isLoaded]);

  const startNewChat = useCallback(() => {
    setActiveConversationId(null);
  }, []);

  const selectConversation = useCallback((id: string) => {
    setActiveConversationId(id);
  }, []);

  const deleteConversation = useCallback((id: string) => {
    setConversations((current) =>
      current.filter((conversation) => conversation.id !== id),
    );
    setActiveConversationId((current) => current === id ? null : current);
  }, []);

  const addUserMessage = useCallback(
    (content: string) => {
      const message: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'user',
        content,
      };
      const existingConversation = conversations.find(
        ({ id }) => id === activeConversationId,
      );

      if (existingConversation) {
        setConversations((current) =>
          current.map((conversation) =>
            conversation.id === activeConversationId
              ? {
                  ...conversation,
                  updatedAt: new Date().toISOString(),
                  messages: [...conversation.messages, message],
                }
              : conversation,
          ),
        );
        return existingConversation.id;
      }

      const id = crypto.randomUUID();
      const conversation: Conversation = {
        id,
        title: content.length > 56 ? `${content.slice(0, 53)}...` : content,
        updatedAt: new Date().toISOString(),
        messages: [message],
      };
      setConversations((current) => [conversation, ...current]);
      setActiveConversationId(id);
      return id;
    },
    [activeConversationId, conversations],
  );

  const addAssistantMessage = useCallback(
    (conversationId: string, response: ChatResponse) => {
      const message: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: response.answer,
        sources: response.sources,
        status: response.status,
      };
      setConversations((current) =>
        current.map((conversation) =>
          conversation.id === conversationId
            ? {
                ...conversation,
                updatedAt: new Date().toISOString(),
                messages: [...conversation.messages, message],
              }
            : conversation,
        ),
      );
    },
    [],
  );

  const activeConversation = conversations.find(
    ({ id }) => id === activeConversationId,
  ) ?? null;
  const value = useMemo(
    () => ({
      conversations,
      activeConversation,
      activeConversationId,
      addUserMessage,
      addAssistantMessage,
      selectConversation,
      deleteConversation,
      startNewChat,
    }),
    [
      conversations,
      activeConversation,
      activeConversationId,
      addUserMessage,
      addAssistantMessage,
      selectConversation,
      deleteConversation,
      startNewChat,
    ],
  );

  return (
    <ChatHistoryContext.Provider value={value}>
      {children}
    </ChatHistoryContext.Provider>
  );
}

export function useChatHistory(): ChatHistoryContextValue {
  const context = useContext(ChatHistoryContext);
  if (!context) {
    throw new Error('useChatHistory must be used within ChatHistoryProvider.');
  }
  return context;
}
