/** Renders loading and error states for a dashboard resource. */
export default function Async({ state, children }) {
  if (state.data === null && state.loading) return <p className="loading" aria-busy="true">Loading your shop book.</p>;
  if (state.data === null) return <p className="notice notice--bad" role="alert">{state.error || 'Could not load this page.'}</p>;
  return children(state.data);
}
