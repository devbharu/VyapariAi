import { LoaderCircle, Mic, Square, Volume2 } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { useAssistant } from '../../context/AssistantContext';

const COPY = {
  idle: { label: 'Start speaking', status: 'Tap to speak', Icon: Mic },
  recording: { label: 'Stop and send', status: 'Listening. Tap to send.', Icon: Square },
  thinking: { label: 'Working', status: 'Working on it', Icon: LoaderCircle },
  speaking: { label: 'Stop speaking', status: 'Speaking. Tap to stop.', Icon: Volume2 },
};

function fmtTime(ms) {
  const totalSec = Math.floor(ms / 1000);
  const mins = Math.floor(totalSec / 60);
  const secs = String(totalSec % 60).padStart(2, '0');
  return `${mins}:${secs}`;
}

export default function VoiceDock() {
  const { status, error, elapsedMs, maxRecordMs, toggleRecording, subscribeLevel } = useAssistant();
  const micRef = useRef(null);
  const { label, status: text, Icon } = COPY[status];

  useEffect(() => subscribeLevel((v) => micRef.current?.style.setProperty('--level', v.toFixed(3))), [subscribeLevel]);

  return (
    <div className="dock">
      {error && <p className="notice notice--bad dock__error" role="alert">{error}</p>}
      <button
        ref={micRef}
        type="button"
        className="mic"
        data-state={status}
        aria-label={label}
        disabled={status === 'thinking'}
        onClick={toggleRecording}
      >
        <Icon size={34} aria-hidden="true" className={status === 'thinking' ? 'mic__spin' : undefined} />
      </button>
      <p className="dock__status" aria-live="polite">{text}</p>
      {status === 'recording' && (
        <p className="dock__timer">{fmtTime(elapsedMs)} / {fmtTime(maxRecordMs)}</p>
      )}
    </div>
  );
}
