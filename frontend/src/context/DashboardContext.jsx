import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';

const DashboardContext = createContext(null);

export function DashboardProvider({ children }) {
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);
  const seedDemo = useCallback(async () => {
    const result = await api.post('/dashboard/seed');
    refresh();
    return result;
  }, [refresh]);
  const clearDb = useCallback(async () => {
    const result = await api.post('/dashboard/clear');
    refresh();
    return result;
  }, [refresh]);
  const value = useMemo(() => ({ version, refresh, seedDemo, clearDb }), [version, refresh, seedDemo, clearDb]);
  return <DashboardContext.Provider value={value}>{children}</DashboardContext.Provider>;
}

export function useDashboard() {
  const ctx = useContext(DashboardContext);
  if (!ctx) throw new Error('useDashboard must be used inside DashboardProvider');
  return ctx;
}

/** Loads /api/dashboard/<path> and reloads whenever a voice action changes the books. */
export function useDashboardResource(path) {
  const { version } = useDashboard();
  const [state, setState] = useState({ data: null, loading: true, error: null });

  useEffect(() => {
    let alive = true;
    setState((s) => ({ ...s, loading: s.data === null, error: null }));
    api
      .get(`/dashboard/${path}`)
      .then((data) => alive && setState({ data, loading: false, error: null }))
      .catch((e) => alive && setState((s) => ({ ...s, loading: false, error: e.message })));
    return () => { alive = false; };
  }, [path, version]);

  return state;
}
