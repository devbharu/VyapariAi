import { useEffect, useRef } from 'react';
import ArtifactPanel from '../components/assistant/ArtifactPanel';
import ExamplePrompts from '../components/assistant/ExamplePrompts';
import LanguagePicker from '../components/assistant/LanguagePicker';
import ModeToggle from '../components/assistant/ModeToggle';
import TurnRow from '../components/assistant/TurnRow';
import VoiceDock from '../components/assistant/VoiceDock';
import { useAssistant } from '../context/AssistantContext';

export default function AssistantPage() {
  const { turns } = useAssistant();
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [turns.length]);

  return (
    <div className="assistant">
      <section className="assistant__main" aria-label="Conversation">
        <header className="assistant__bar">
          <ModeToggle />
          <LanguagePicker />
        </header>
        <div className="assistant__feed">
          {turns.length === 0 ? <ExamplePrompts /> : turns.map((t) => <TurnRow key={t.id} turn={t} />)}
          <div ref={endRef} />
        </div>
        <VoiceDock />
      </section>
      <ArtifactPanel />
    </div>
  );
}
