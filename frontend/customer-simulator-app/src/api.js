const DEFAULT_API_BASE =
  typeof window !== 'undefined' && window.location.port === '8000'
    ? window.location.origin
    : '';

export function getApiBaseUrl() {
  const saved = localStorage.getItem('api_base_url');
  if (saved) return saved.replace(/\/$/, '');
  if (DEFAULT_API_BASE) return DEFAULT_API_BASE;
  return '';
}

export function setApiBaseUrl(url) {
  localStorage.setItem('api_base_url', url.trim().replace(/\/$/, ''));
}

export function getTraineeId() {
  let id = localStorage.getItem('sim_trainee_id');
  if (!id) {
    id = 'trainee-' + Math.random().toString(36).slice(2, 8);
    localStorage.setItem('sim_trainee_id', id);
  }
  return id;
}

export function setTraineeId(id) {
  const cleaned = id.trim();
  if (cleaned) {
    localStorage.setItem('sim_trainee_id', cleaned);
  }
  return getTraineeId();
}

async function apiRequest(path, options = {}) {
  const base = getApiBaseUrl();
  const url = `${base}${path}`;
  const headers = {
    'Content-Type': 'application/json',
    'X-Trainee-ID': getTraineeId(),
    ...(options.headers || {})
  };

  const res = await fetch(url, { ...options, headers });
  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!res.ok) {
    const detail = data?.detail;
    const msg =
      typeof detail === 'object' && detail !== null
        ? detail.message || JSON.stringify(detail)
        : detail || res.statusText || `HTTP ${res.status}`;
    const err = new Error(msg);
    err.status = res.status;
    err.code = typeof detail === 'object' && detail !== null ? detail.code : null;
    throw err;
  }

  return data;
}

export const simApi = {
  getConfig() {
    return apiRequest('/api/customer-simulation/config');
  },
  getDashboard() {
    return apiRequest('/api/customer-simulation/dashboard');
  },
  getProducts() {
    return apiRequest('/api/products');
  },
  listSessions(limit = 50) {
    return apiRequest(`/api/customer-simulation/sessions?limit=${limit}`);
  },
  createSession(payload) {
    return apiRequest('/api/customer-simulation/sessions', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },
  startSession(simulationId) {
    return apiRequest(`/api/customer-simulation/sessions/${encodeURIComponent(simulationId)}/start`, {
      method: 'POST'
    });
  },
  getSession(simulationId) {
    return apiRequest(`/api/customer-simulation/sessions/${encodeURIComponent(simulationId)}`);
  },
  getMessages(simulationId) {
    return apiRequest(`/api/customer-simulation/sessions/${encodeURIComponent(simulationId)}/messages`);
  },
  getKbSuggestions(simulationId) {
    return apiRequest(`/api/customer-simulation/sessions/${encodeURIComponent(simulationId)}/kb-suggestions`);
  },
  sendMessage(simulationId, messageText) {
    return apiRequest(`/api/customer-simulation/sessions/${encodeURIComponent(simulationId)}/messages`, {
      method: 'POST',
      body: JSON.stringify({ message_text: messageText })
    });
  },
  continueSession(simulationId) {
    return apiRequest(`/api/customer-simulation/sessions/${encodeURIComponent(simulationId)}/continue`, {
      method: 'POST'
    });
  },
  endSession(simulationId) {
    return apiRequest(`/api/customer-simulation/sessions/${encodeURIComponent(simulationId)}/end`, {
      method: 'POST'
    });
  }
};
