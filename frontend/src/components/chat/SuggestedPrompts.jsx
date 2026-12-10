const prompts = [
  'Find two-bedroom apartments in Guildford.',
  'Show rental listings below 2000.',
  'Which listings are marked as new homes?',
];

export default function SuggestedPrompts({ onSelect }) {
  return (
    <div className="suggested-prompts" aria-label="Suggested prompts">
      {prompts.map((prompt) => (
        <button key={prompt} onClick={() => onSelect(prompt)} type="button">
          {prompt}
        </button>
      ))}
    </div>
  );
}
