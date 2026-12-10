import type { ReactNode } from 'react';

type MessageBubbleProps = {
  role?: 'user' | 'assistant';
  status?: string | null;
  children: ReactNode;
};

export default function MessageBubble({
  role = 'assistant',
  children,
  status,
}: MessageBubbleProps) {
  const validStatus = typeof status === 'string' ? status : '';
  return (
    <article className={`message ${role}${validStatus ? ` status-${validStatus}` : ''}`}>
      {validStatus && validStatus !== 'success' && validStatus !== 'error' && (
        <span className="message-status">{validStatus.replaceAll('_', ' ')}</span>
      )}
      <p>{children}</p>
    </article>
  );
}
