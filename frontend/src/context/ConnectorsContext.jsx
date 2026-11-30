import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';

const ConnectorsContext = createContext(null);

export function ConnectorsProvider({ children }) {
  const [toolkits, setToolkits] = useState([]);
  const [oauthConfig, setOauthConfig] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const reload = useCallback(async () => {
    try {
      const [apps, oauth] = await Promise.all([
        api.get('/connectors'),
        api.get('/connectors/oauth/config').catch(() => null),
      ]);
      setToolkits(apps);
      if (oauth) setOauthConfig(oauth);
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

  const saveOAuthConfig = useCallback(async (clientId, clientSecret) => {
    const next = await api.put('/connectors/oauth/config', {
      client_id: clientId,
      client_secret: clientSecret,
    });
    setOauthConfig(next);
    await reload();
    return next;
  }, [reload]);

  const clearOAuthConfig = useCallback(async () => {
    const next = await api.delete('/connectors/oauth/config');
    setOauthConfig(next);
    await reload();
    return next;
  }, [reload]);

  const value = useMemo(
    () => ({
      toolkits,
      oauthConfig,
      loading,
      error,
      reload,
      connect,
      disconnect,
      saveRecipients,
      saveOAuthConfig,
      clearOAuthConfig,
    }),
    [toolkits, oauthConfig, loading, error, reload, connect, disconnect, saveRecipients, saveOAuthConfig, clearOAuthConfig],
  );
  return <ConnectorsContext.Provider value={value}>{children}</ConnectorsContext.Provider>;
}

export function useConnectors() {
  const ctx = useContext(ConnectorsContext);
  if (!ctx) throw new Error('useConnectors must be used inside ConnectorsProvider');
  return ctx;
}
