import { X } from 'lucide-react';
import { useAssistant } from '../../context/AssistantContext';
import ArtifactView from '../artifacts/ArtifactView';

export default function ArtifactPanel() {
  const { activeArtifact, panelOpen, closePanel } = useAssistant();
  return (
    <aside className="panel" data-open={panelOpen} aria-label="Result">
      <button type="button" className="panel__close btn btn--quiet" onClick={closePanel}>
        <X size={18} aria-hidden="true" /> Close
      </button>
      {activeArtifact ? (
        <ArtifactView artifact={activeArtifact} />
      ) : (
        <p className="panel__empty">Numbers, tables and confirmations from your voice commands open here.</p>
      )}
    </aside>
  );
}
