import { Check, TriangleAlert } from 'lucide-react';
import { useAssistant } from '../../context/AssistantContext';
import { useSettings } from '../../context/SettingsContext';
import { timeOf } from '../../lib/format';
import ArtifactChip from './ArtifactChip';

export default function TurnRow({ turn }) {
  const { activeKey, selectArtifact } = useAssistant();
  const { languages } = useSettings();
  const spoken = languages.find((l) => l.code === turn.language)?.name;
  const quiet = turn.mode === 'dictation' && turn.reply.ok;

  return (
    <article className="turn">
      <time className="turn__time" dateTime={new Date(turn.at).toISOString()}>{timeOf(turn.at)}</time>
      <div className="turn__body">
        <p className="turn__said">
          {turn.transcript}
          {spoken && <span className="turn__lang"> {spoken}</span>}
        </p>
        <p className={`turn__reply ${turn.reply.ok ? '' : 'turn__reply--bad'}`}>
          {quiet && <Check size={18} aria-hidden="true" />}
          {!turn.reply.ok && <TriangleAlert size={18} aria-hidden="true" />}
          {turn.reply.text}
        </p>
        {turn.reply.artifacts.length > 0 && (
          <div className="turn__artifacts">
            {turn.reply.artifacts.map((a, i) => (
              <ArtifactChip
                key={i}
                artifact={a}
                active={activeKey === `${turn.id}:${i}`}
                onOpen={() => selectArtifact(`${turn.id}:${i}`)}
              />
            ))}
          </div>
        )}
      </div>
    </article>
  );
}
