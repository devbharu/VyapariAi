import { useSettings } from '../../context/SettingsContext';

export default function LanguagePicker() {
  const { prefs, update, languages } = useSettings();
  const label = (l) => (l.name === l.native_name ? l.name : `${l.name} (${l.native_name})`);
  return (
    <div className="langs">
      <label className="langs__item">
        <span>I speak</span>
        <select className="field" value={prefs.inputLanguage} onChange={(e) => update({ inputLanguage: e.target.value })}>
          <option value="auto">Detect automatically</option>
          {languages.map((l) => <option key={l.code} value={l.code}>{label(l)}</option>)}
        </select>
      </label>
      <label className="langs__item">
        <span>Reply in</span>
        <select className="field" value={prefs.replyLanguage} onChange={(e) => update({ replyLanguage: e.target.value })}>
          <option value="same">Same as I speak</option>
          {languages.map((l) => <option key={l.code} value={l.code}>{label(l)}</option>)}
        </select>
      </label>
    </div>
  );
}
