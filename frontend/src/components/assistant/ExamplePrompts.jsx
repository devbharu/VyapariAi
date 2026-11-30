import { useAssistant } from '../../context/AssistantContext';

const EXAMPLES = [
  { text: 'I sold 5 kg of rice at 60 rupees to Ramesh on credit', language: 'English' },
  { text: 'ರಮೇಶ್ ಗೆ 5 ಕೆಜಿ ಅಕ್ಕಿ 60 ರೂಪಾಯಿಗೆ ಸಾಲಕ್ಕೆ ಮಾರಿದೆ', language: 'Kannada' },
  { text: 'आज की बिक्री कितनी हुई?', language: 'Hindi' },
  { text: 'How much sugar is left?', language: 'English' },
  { text: 'Who owes me money?', language: 'English' },
];

export default function ExamplePrompts() {
  const { sendText, status, micSupported } = useAssistant();
  return (
    <div className="start">
      <h2 className="start__title">Speak, and the shop book updates itself.</h2>
      <p className="start__lead">
        {micSupported
          ? 'Tap the microphone and say a sale, an expense, a payment or a question, in any Indian language.'
          : 'This browser cannot record audio. Tap an example below to see how it works.'}
      </p>
      <ul className="start__list">
        {EXAMPLES.map((e) => (
          <li key={e.text}>
            <button type="button" className="start__example" disabled={status !== 'idle'} onClick={() => sendText(e.text)}>
              <span>{e.text}</span>
              <span className="start__lang">{e.language}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
