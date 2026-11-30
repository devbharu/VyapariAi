import { ChevronRight } from 'lucide-react';
import { artifactMeta } from '../artifacts/artifactMeta';

export default function ArtifactChip({ artifact, active, onOpen }) {
  const { Icon, kind, title } = artifactMeta(artifact);
  return (
    <button type="button" className="chip" aria-pressed={active} onClick={onOpen}>
      <Icon size={20} aria-hidden="true" />
      <span className="chip__text">
        <span className="chip__title">{title}</span>
        <span className="chip__kind">{kind}</span>
      </span>
      <ChevronRight size={18} aria-hidden="true" />
    </button>
  );
}
