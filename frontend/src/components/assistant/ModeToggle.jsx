import { AudioLines, PenLine } from 'lucide-react';
import { useSettings } from '../../context/SettingsContext';

const MODES = [
  { id: 'assistant', label: 'Assistant', hint: 'Talks back to you', Icon: AudioLines },
  { id: 'dictation', label: 'Dictation', hint: 'Records quietly, no spoken reply', Icon: PenLine },
];

export default function ModeToggle() {
  const { prefs, update } = useSettings();
  const current = MODES.find((m) => m.id === prefs.mode);
  return (
    <div className="mode">
      <div className="mode__group" role="radiogroup" aria-label="Voice mode">
        {MODES.map(({ id, label, Icon }) => (
          <button
            key={id}
            type="button"
            role="radio"
            aria-checked={prefs.mode === id}
            className="mode__option"
            onClick={() => update({ mode: id })}
          >
            <Icon size={18} aria-hidden="true" />
            {label}
          </button>
        ))}
      </div>
      <p className="mode__hint">{current.hint}</p>
    </div>
  );
}
