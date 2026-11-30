import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef, useState } from 'react';
import { api } from '../api/client';
import { AudioPlayer } from '../services/AudioPlayer';
import { MAX_RECORD_MS, VoiceRecorder } from '../services/VoiceRecorder';
import { useDashboard } from './DashboardContext';
import { useSettings } from './SettingsContext';

const initial = { turns: [], status: 'idle', error: null, activeKey: null, panelOpen: false };

function reducer(state, action) {
  switch (action.type) {
    case 'status':
      return { ...state, status: action.status, error: null };
    case 'error':
      return { ...state, status: 'idle', error: action.message };
    case 'turn': {
      const hasArtifact = action.turn.reply.artifacts.length > 0;
      return {
        ...state,
        turns: [...state.turns, action.turn],
        activeKey: hasArtifact ? `${action.turn.id}:0` : state.activeKey,
      };
    }
    case 'select':
      return { ...state, activeKey: action.key, panelOpen: true };
    case 'closePanel':
      return { ...state, panelOpen: false };
    default:
      return state;
  }
}

const AssistantContext = createContext(null);
const newId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;

export function AssistantProvider({ children }) {
  const { prefs, sessionId } = useSettings();
  const { refresh } = useDashboard();
  const [state, dispatch] = useReducer(reducer, initial);
  const [elapsedMs, setElapsedMs] = useState(0);
  const listeners = useRef(new Set());
  const finishRef = useRef(null);

  const [player] = useState(() => new AudioPlayer());
  const [recorder] = useState(
    () =>
      new VoiceRecorder({
        onLevel: (v) => listeners.current.forEach((fn) => fn(v)),
        onAutoStop: () => finishRef.current?.(),
        onTick: (ms) => setElapsedMs(ms),
      }),
  );

  const deliver = useCallback(
    async (transcript, detectedLanguage, res) => {
      dispatch({
        type: 'turn',
        turn: {
          id: newId(),
          at: Date.now(),
          transcript,
          language: detectedLanguage,
          mode: res.mode,
          reply: { text: res.text, kind: res.kind, ok: res.ok, artifacts: res.artifacts || [] },
        },
      });
      if (res.kind === 'write' || res.kind === 'tool') refresh();
      if (res.audio && res.mode === 'assistant') {
        dispatch({ type: 'status', status: 'speaking' });
        await player.play(res.audio, res.audio_mime || 'audio/wav');
      }
      dispatch({ type: 'status', status: 'idle' });
    },
    [player, refresh],
  );

  const finishRecording = useCallback(async () => {
    dispatch({ type: 'status', status: 'thinking' });
    try {
      const blobs = await recorder.stopAll();
      const form = new FormData();
      blobs.forEach((blob, idx) => {
        const ext = VoiceRecorder.extension(blob.type);
        const name = blobs.length === 1 ? `speech.${ext}` : `speech-${idx + 1}.${ext}`;
        form.append('audio', blob, name);
      });
      form.append('mode', prefs.mode);
      form.append('input_language', prefs.inputLanguage);
      form.append('reply_language', prefs.replyLanguage);
      form.append('session_id', sessionId);
      const res = await api.postForm('/agent/voice-turn', form);
      await deliver(res.transcript, res.detected_language, res);
    } catch (e) {
      dispatch({ type: 'error', message: e.message });
    }
  }, [recorder, prefs, sessionId, deliver]);
  finishRef.current = finishRecording;

  const toggleRecording = useCallback(async () => {
    if (state.status === 'speaking') {
      player.stop();
      dispatch({ type: 'status', status: 'idle' });
    } else if (state.status === 'recording') {
      await finishRecording();
    } else if (state.status === 'idle') {
      player.unlock();
      try {
        await recorder.start();
        dispatch({ type: 'status', status: 'recording' });
      } catch (e) {
        dispatch({ type: 'error', message: e.message });
      }
    }
  }, [state.status, player, recorder, finishRecording]);

  /** Typed example phrases (and a fallback when no microphone is available). */
  const sendText = useCallback(
    async (text) => {
      if (state.status !== 'idle') return;
      dispatch({ type: 'status', status: 'thinking' });
      try {
        const res = await api.post('/agent/turn', {
          text, mode: prefs.mode, session_id: sessionId,
          input_language: prefs.inputLanguage, reply_language: prefs.replyLanguage,
        });
        if (prefs.mode === 'assistant') {
          try {
            const speech = await api.post('/voice/speak', { text: res.text, language: res.language });
            res.audio = speech.audio;
            res.audio_mime = speech.mime_type;
          } catch { /* the written reply is enough */ }
        }
        await deliver(text, res.language, res);
      } catch (e) {
        dispatch({ type: 'error', message: e.message });
      }
    },
    [state.status, prefs, sessionId, deliver],
  );

  useEffect(() => () => { recorder.cancel(); player.stop(); }, [recorder, player]);

  const activeArtifact = useMemo(() => {
    if (!state.activeKey) return null;
    const [turnId, index] = state.activeKey.split(':');
    return state.turns.find((t) => t.id === turnId)?.reply.artifacts[Number(index)] ?? null;
  }, [state.activeKey, state.turns]);

  const subscribeLevel = useCallback((fn) => {
    listeners.current.add(fn);
    return () => listeners.current.delete(fn);
  }, []);

  const value = useMemo(
    () => ({
      ...state,
      elapsedMs,
      maxRecordMs: MAX_RECORD_MS,
      activeArtifact,
      micSupported: VoiceRecorder.supported(),
      toggleRecording,
      sendText,
      subscribeLevel,
      selectArtifact: (key) => dispatch({ type: 'select', key }),
      closePanel: () => dispatch({ type: 'closePanel' }),
    }),
    [state, elapsedMs, activeArtifact, toggleRecording, sendText, subscribeLevel],
  );
  return <AssistantContext.Provider value={value}>{children}</AssistantContext.Provider>;
}

export function useAssistant() {
  const ctx = useContext(AssistantContext);
  if (!ctx) throw new Error('useAssistant must be used inside AssistantProvider');
  return ctx;
}
