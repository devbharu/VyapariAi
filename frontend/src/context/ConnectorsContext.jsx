import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';

const ConnectorsContext = createContext(null);

export function ConnectorsProvider({ children }) {
  const [toolkits, setToolkits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const reload = useCallback(async () => {
    try {
      setToolkits(await api.get('/connectors'));
      setError(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { reload(); }, [reload]);

  const connect = useCallback(async (slug) => {
    const { auth_url } = await api.post(`/connectors/${slug}/connect`);
    window.location.assign(auth_url);
  }, []);

  const disconnect = useCallback(async (slug) => {
    await api.delete(`/connectors/${slug}`);
    await reload();
  }, [reload]);

  const saveRecipients = useCallback(async (slug, recipients) => {
    await api.patch(`/connectors/${slug}/config`, { allowed_recipients: recipients });
    await reload();
  }, [reload]);

  const value = useMemo(
    () => ({ toolkits, loading, error, reload, connect, disconnect, saveRecipients }),
    [toolkits, loading, error, reload, connect, disconnect, saveRecipients],
  );
  return <ConnectorsContext.Provider value={value}>{children}</ConnectorsContext.Provider>;
}

export function useConnectors() {
  const ctx = useContext(ConnectorsContext);
  if (!ctx) throw new Error('useConnectors must be used inside ConnectorsProvider');
  return ctx;
}
