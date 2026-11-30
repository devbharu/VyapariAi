import { BarChart3, FileSpreadsheet, Hash, ListChecks, Mail, Plug, Table2 } from 'lucide-react';

const TOOLKIT_ICONS = { gmail: Mail, google_sheets: FileSpreadsheet };

export function artifactMeta(a) {
  switch (a.type) {
    case 'metric':
      return { Icon: Hash, kind: 'Number', title: a.title || a.label };
    case 'table':
      return { Icon: Table2, kind: `Table, ${a.rows.length} ${a.rows.length === 1 ? 'row' : 'rows'}`, title: a.title || 'Table' };
    case 'bar':
      return { Icon: BarChart3, kind: 'Chart', title: a.title || 'Chart' };
    case 'changes':
      return { Icon: ListChecks, kind: `${a.items.length} ${a.items.length === 1 ? 'change' : 'changes'}`, title: a.title || 'Entry recorded' };
    case 'action':
      return { Icon: TOOLKIT_ICONS[a.toolkit] || Plug, kind: a.app || 'App', title: a.title || a.app };
    default:
      return { Icon: Table2, kind: 'Result', title: a.title || 'Result' };
  }
}
