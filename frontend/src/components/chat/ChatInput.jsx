'use client';

import { useState } from 'react';

export default function ChatInput({ onSend, disabled = false }) {
  const [message, setMessage] = useState('');

  function handleSubmit(event) {
    event.preventDefault();
    const trimmedMessage = message.trim();
    if (!trimmedMessage) return;

    const accepted = onSend(trimmedMessage);
    if (accepted !== false) setMessage('');
  }

  return (
    <form className="chat-input" onSubmit={handleSubmit}>
      <input
        aria-label="Message"
        disabled={disabled}
        onChange={(event) => setMessage(event.target.value)}
        placeholder="Ask about your properties..."
        value={message}
      />
      <button disabled={disabled || !message.trim()} type="submit">Send</button>
    </form>
  );
}
