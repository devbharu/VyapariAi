import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';

const FALLBACK_LANGUAGES = [
  { code: 'hi-IN', name: 'Hindi', native_name: 'हिन्दी' },
  { code: 'kn-IN', name: 'Kannada', native_name: 'ಕನ್ನಡ' },
  { code: 'en-IN', name: 'English', native_name: 'English' },
  { code: 'ta-IN', name: 'Tamil', native_name: 'தமிழ்' },
  { code: 'te-IN', name: 'Telugu', native_name: 'తెలుగు' },
  { code: 'ml-IN', name: 'Malayalam', native_name: 'മലയാളം' },
  { code: 'mr-IN', name: 'Marathi', native_name: 'मराठी' },
  { code: 'bn-IN', name: 'Bengali', native_name: 'বাংলা' },
  { code: 'gu-IN', name: 'Gujarati', native_name: 'ગુજરાતી' },
  { code: 'pa-IN', name: 'Punjabi', native_name: 'ਪੰਜਾਬੀ' },
  { code: 'od-IN', name: 'Odia', native_name: 'ଓଡ଼ିଆ' },
];

const KEY = 'vyapari.settings.v1';
const DEFAULTS = { mode: 'assistant', inputLanguage: 'auto', replyLanguage: 'same' };

function loadPrefs() {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || '{}') };
  } catch {
    return DEFAULTS;
  }
}

function makeSessionId() {
  const existing = sessionStorage.getItem('vyapari.session');
  if (existing) return existing;
  const id = `s-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
  sessionStorage.setItem('vyapari.session', id);
  return id;
}

const SettingsContext = createContext(null);

export function SettingsProvider({ children }) {
  const [prefs, setPrefs] = useState(loadPrefs);
  const [languages, setLanguages] = useState(FALLBACK_LANGUAGES);
  const sessionId = useMemo(makeSessionId, []);

  useEffect(() => {
    api.get('/languages').then(setLanguages).catch(() => {});
  }, []);
  useEffect(() => localStorage.setItem(KEY, JSON.stringify(prefs)), [prefs]);

  const update = useCallback((patch) => setPrefs((p) => ({ ...p, ...patch })), []);
  const value = useMemo(() => ({ prefs, update, languages, sessionId }), [prefs, update, languages, sessionId]);
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings() {
  const ctx = useContext(SettingsContext);
  if (!ctx) throw new Error('useSettings must be used inside SettingsProvider');
  return ctx;
}
