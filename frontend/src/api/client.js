export class ApiError extends Error {
  constructor(message, code = 'error', status = 0) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

function normalizeBase(raw) {
  const trimmed = String(raw || '').trim().replace(/\/+$/, '');
  if (!trimmed) return '/api';
  return trimmed.endsWith('/api') ? trimmed : `${trimmed}/api`;
}

export class ApiClient {
  constructor(base = import.meta.env.VITE_API_URL) {
    this.base = normalizeBase(base);
  }

  async #request(path, options = {}) {
    let response;
    try {
      response = await fetch(`${this.base}${path}`, options);
    } catch {
      throw new ApiError('Cannot reach the server. Check that the backend is running.', 'network');
    }
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const err = body.error || {};
      throw new ApiError(err.message || `Request failed (${response.status}).`, err.code, response.status);
    }
    return body;
  }

  get(path) { return this.#request(path); }
  delete(path) { return this.#request(path, { method: 'DELETE' }); }
  post(path, json) {
    return this.#request(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(json ?? {}),
    });
  }
  patch(path, json) {
    return this.#request(path, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(json ?? {}),
    });
  }
  put(path, json) {
    return this.#request(path, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(json ?? {}),
    });
  }
  postForm(path, formData) { return this.#request(path, { method: 'POST', body: formData }); }
}

export const api = new ApiClient();
