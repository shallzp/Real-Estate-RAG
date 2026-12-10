'use client';

import { useMemo, useRef, useState } from 'react';
import DatasetSelector from '../datasets/DatasetSelector';
import PropertyFilters from '../properties/PropertyFilters.jsx';
import { getApiErrorMessage } from '../../services/api/client';
import { queryChat } from '../../services/api/chat';
import type { ChatQuery } from '../../services/api/chat';
import type {
  ChatResponse,
  PropertyFilters as PropertyFilterValues,
} from '../../services/api/types';
import { useAppData } from '../../store/AppDataProvider';
import ChatInput from './ChatInput.jsx';
import MessageBubble from './MessageBubble';
import SuggestedPrompts from './SuggestedPrompts.jsx';
import { useChatHistory } from '../../store/ChatHistoryProvider';

type PendingQuestion = ChatQuery & { conversationId: string };

function display(value: unknown): string {
  if (
    value === null ||
    value === undefined ||
    value === '' ||
    (typeof value !== 'string' &&
      typeof value !== 'number' &&
      typeof value !== 'boolean')
  ) {
    return 'Not available';
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  return String(value);
}

function latestSources(
  messages: Array<{
    role: 'user' | 'assistant';
    sources?: ChatResponse['sources'];
  }>,
) {
  return [...messages]
    .reverse()
    .find((message) => message.role === 'assistant')?.sources ?? [];
}

export default function ChatWindow() {
  const {
    activeConversation,
    addUserMessage,
    addAssistantMessage,
  } = useChatHistory();
  const {
    datasetsLoaded,
    datasetsLoading,
    datasetsError,
    selectedDatasetId,
    datasets,
    searchableDatasets,
  } = useAppData();
  const [isSending, setIsSending] = useState(false);
  const [requestError, setRequestError] = useState('');
  const [failedRequest, setFailedRequest] = useState<PendingQuestion | null>(null);
  const [filters, setFilters] = useState<PropertyFilterValues>({});
  const [filtersApplied, setFiltersApplied] = useState(false);
  const requestInFlight = useRef(false);

  const sources = useMemo(
    () => latestSources(activeConversation?.messages ?? []),
    [activeConversation?.messages],
  );

  async function sendRequest(request: PendingQuestion) {
    if (requestInFlight.current) return;
    requestInFlight.current = true;
    setIsSending(true);
    setRequestError('');
    try {
      const response = await queryChat({
        question: request.question,
        dataset_id: request.dataset_id,
        filters: request.filters,
      });
      addAssistantMessage(request.conversationId, response);
      setFailedRequest(null);
    } catch (error) {
      setFailedRequest(request);
      setRequestError(getApiErrorMessage(error));
    } finally {
      requestInFlight.current = false;
      setIsSending(false);
    }
  }

  function handleSend(question: string) {
    if (isSending) return false;
    if (!question.trim()) return false;
    if (!selectedDatasetId) {
      setRequestError('Select a dataset before asking a property question.');
      return false;
    }
    setRequestError('');
    const conversationId = addUserMessage(question.trim(), selectedDatasetId);
    void sendRequest({
      conversationId,
      question: question.trim(),
      dataset_id: selectedDatasetId,
      filters: Object.keys(filters).length ? filters : undefined,
    });
    return true;
  }

  function applyChatFilters(nextFilters: PropertyFilterValues) {
    setFilters(nextFilters);
    setFiltersApplied(Object.keys(nextFilters).length > 0);
  }

  const selectedDataset = datasets.find(
    (dataset) => dataset.dataset_id === selectedDatasetId,
  );

  return (
    <section className="assistant-view" aria-label="Assistant chat">
      <header className="conversation-header">
        <div>
          <p className="eyebrow">REAL ESTATE ASSISTANT</p>
          <h1>{activeConversation?.title ?? 'Start a conversation'}</h1>
        </div>
        <div className="conversation-dataset">
          <DatasetSelector label="Search dataset" disabled={isSending} />
        </div>
      </header>

      <div className="conversation-layout">
        <div className="conversation-panel">
          <div className="chat-messages" aria-live="polite">
            {activeConversation?.messages.length ? (
              activeConversation.messages.map((message) => (
                <MessageBubble
                  key={message.id}
                  role={message.role}
                  status={message.status}
                >
                  {message.content}
                </MessageBubble>
              ))
            ) : (
              <div className="welcome-state">
                <div className="assistant-mark" aria-hidden="true">E</div>
                <h2>How can I help with your properties?</h2>
                <p>
                  Ask a question grounded in the selected rental dataset.
                </p>
                <SuggestedPrompts onSelect={handleSend} />
              </div>
            )}
            {isSending && (
              <MessageBubble role="assistant">
                Searching the selected dataset…
              </MessageBubble>
            )}
          </div>

          <details className="chat-filter-details">
            <summary>
              Optional metadata filters
              {filtersApplied ? ' · applied to the next question' : ''}
            </summary>
            <PropertyFilters
              compact
              disabled={isSending}
              onApply={applyChatFilters}
            />
          </details>

          {datasetsLoaded && searchableDatasets.length === 0 && (
            <p className="api-error" role="status">
              Upload a CSV in Knowledge Base before starting a chat.
            </p>
          )}
          {datasetsError && (
            <p className="api-error" role="alert">{datasetsError}</p>
          )}
          {requestError && (
            <div className="chat-error" role="alert">
              <span>{requestError}</span>
              {failedRequest && (
                <button
                  className="text-button"
                  disabled={isSending}
                  onClick={() => void sendRequest(failedRequest)}
                  type="button"
                >
                  Retry
                </button>
              )}
            </div>
          )}

          <ChatInput
            disabled={isSending || datasetsLoading || !selectedDatasetId}
            onSend={handleSend}
          />
        </div>

        <aside className="citations-panel" aria-label="Retrieved property sources">
          <div className="citations-heading">
            <h2>Sources</h2>
            <span>{sources.length}</span>
          </div>
          {sources.length > 0 ? (
            <div className="citation-list">
              {sources.map((source, index) => (
                <article
                  className="citation-card"
                  key={source.record_id ?? `${source.property_id}-${index}`}
                >
                  <p className="eyebrow">[{source.property_id ?? 'Source'}]</p>
                  <h3>{display(source.address)}</h3>
                  <dl>
                    <div><dt>Type</dt><dd>{display(source.type)}</dd></div>
                    <div><dt>Bedrooms</dt><dd>{display(source.bedrooms)}</dd></div>
                    <div><dt>Bathrooms</dt><dd>{display(source.bathrooms)}</dd></div>
                    <div><dt>Rental price</dt><dd>{display(source.price)}</dd></div>
                    <div><dt>Flood risk</dt><dd>{display(source.flood_risk)}</dd></div>
                    <div><dt>New home</dt><dd>{display(source.is_new_home)}</dd></div>
                    <div>
                      <dt>Crime score weight</dt>
                      <dd>{display(source.crime_score_weight)}</dd>
                    </div>
                  </dl>
                  {source.content && (
                    <p className="citation-content">{source.content}</p>
                  )}
                  {source.distance !== null && (
                    <small className="muted">
                      Vector distance: {source.distance.toFixed(4)}
                    </small>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <div className="citations-empty">
              <span aria-hidden="true">▤</span>
              <p>
                {selectedDataset
                  ? 'Sources from the latest answer will appear here.'
                  : 'Select a dataset to begin.'}
              </p>
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}
