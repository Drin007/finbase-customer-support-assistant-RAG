const API_BASE = import.meta.env.VITE_API_URL || '';
const TOKEN_STORAGE_KEY = 'finbase_auth_token';

export function getAuthToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY) || '';
}

export function setAuthToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request(path, options = {}) {
  const token = getAuthToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const contentType = res.headers.get('content-type') || '';
  if (!res.ok) {
    let errMsg = `HTTP ${res.status}`;
    if (contentType.includes('application/json')) {
      const payload = await res.json().catch(() => ({}));
      errMsg = payload.detail || payload.message || errMsg;
    } else {
      errMsg = (await res.text().catch(() => errMsg)) || errMsg;
    }
    throw new Error(errMsg);
  }
  if (contentType.includes('application/json')) {
    return res.json();
  }
  return res;
}

export async function downloadWithAuth(path, fallbackFilename) {
  const token = getAuthToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  const res = await fetch(`${API_BASE}${path}`, { headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fallbackFilename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  // Authentication
  login: (username, password) =>
    request('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    }),
  register: (username, password, fullName, role) =>
    request('/api/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password, full_name: fullName, role }),
    }),
  getMe: () => request('/api/auth/me'),

  // Categories & Knowledge Base
  listCategories: () => request('/api/categories'),
  createCategory: (data) =>
    request('/api/categories', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  updateCategory: (id, data) =>
    request(`/api/categories/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteCategory: (id) =>
    request(`/api/categories/${id}`, { method: 'DELETE' }),
  uploadDocuments: (formData) =>
    request('/api/categories/upload', { method: 'POST', body: formData }),
  listCategoryFiles: (id) => request(`/api/categories/${id}/files`),
  listCategoryChunks: (id, docId = '', q = '') => {
    const qs = new URLSearchParams();
    if (docId) qs.set('doc_id', docId);
    if (q) qs.set('q', q);
    return request(`/api/categories/${id}/chunks${qs.toString() ? `?${qs.toString()}` : ''}`);
  },
  updateFileMarkings: (catId, docId, contentMarkings) =>
    request(`/api/categories/${catId}/files/${docId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content_markings: contentMarkings }),
    }),
  getFileRawText: (catId, docId) =>
    request(`/api/categories/${catId}/files/${docId}/raw-text`),
  saveFileRawText: (catId, docId, text) =>
    request(`/api/categories/${catId}/files/${docId}/raw-text`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    }),
  redactFileText: (catId, docId, customPhrase = '', replacement = '[REDACTED]') =>
    request(`/api/categories/${catId}/files/${docId}/redact`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ custom_phrase: customPhrase, replacement }),
    }),
  saveFileExceptions: (catId, docId, exceptions) =>
    request(`/api/categories/${catId}/files/${docId}/exceptions`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ exceptions }),
    }),
  deleteCategoryFile: (catId, docId) =>
    request(`/api/categories/${catId}/files/${docId}`, { method: 'DELETE' }),
  buildIndex: (id) => request(`/api/categories/${id}/build-index`, { method: 'POST' }),
  updateIndex: (id) => request(`/api/categories/${id}/update-index`, { method: 'POST' }),
  deleteIndex: (id) => request(`/api/categories/${id}/index`, { method: 'DELETE' }),
  verifyCategory: (id) => request(`/api/categories/${id}/verify`, { method: 'POST' }),
  downloadBackup: (id, slug) => downloadWithAuth(`/api/categories/${id}/backup`, `${slug || id}_backup.zip`),
  downloadFile: (catId, docId, filename) =>
    downloadWithAuth(`/api/categories/${catId}/files/${docId}/download`, filename || 'document'),

  // Query with RAG
  queryRag: (payload) =>
    request('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  retrievePreview: (payload) =>
    request('/api/chat/retrieve-preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getChatHistory: (sessionId) => request(`/api/chat/sessions/${sessionId}`),
  clearChatHistory: (sessionId) => request(`/api/chat/sessions/${sessionId}`, { method: 'DELETE' }),

  // Personas & Compliance
  listPersonas: () => request('/api/personas'),
  savePersona: (data) =>
    request('/api/personas', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deletePersona: (id) => request(`/api/personas/${id}`, { method: 'DELETE' }),

  listCompliance: () => request('/api/compliance'),
  saveCompliance: (data) =>
    request('/api/compliance', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteCompliance: (id) => request(`/api/compliance/${id}`, { method: 'DELETE' }),

  // AKM & API Keys
  getAkmStatus: () => request('/api/akm/status'),
  saveAkmKey: (provider, apiKey) =>
    request('/api/akm/keys', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider, api_key: apiKey }),
    }),
  deleteAkmKey: (provider) => request(`/api/akm/keys/${provider}`, { method: 'DELETE' }),
  fetchAkmModels: (provider, refresh = false) =>
    request(`/api/akm/models/${provider}?refresh=${refresh ? 'true' : 'false'}`),
  setAkmDefaults: (provider, model) =>
    request('/api/akm/defaults', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider, model }),
    }),

  // QA Verifier & Corrector
  parseQaText: (rawText) =>
    request('/api/qa/parse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ raw_text: rawText }),
    }),
  runQaPipeline: (payload) =>
    request('/api/qa/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  listQaRuns: (categoryId = '') =>
    request(`/api/qa/runs${categoryId ? `?category_id=${categoryId}` : ''}`),
  listQaCorrections: (categoryId = '') =>
    request(`/api/qa/corrections${categoryId ? `?category_id=${categoryId}` : ''}`),
  saveQaCorrection: (payload) =>
    request('/api/qa/corrections', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  applyQaCorrection: (qaId) => request(`/api/qa/corrections/${qaId}/apply`, { method: 'POST' }),
  deleteQaCorrection: (qaId) => request(`/api/qa/corrections/${qaId}`, { method: 'DELETE' }),

  // Evaluation & Settings
  getEvalDataset: () => request('/api/evaluation/dataset'),
  runRetrievalEval: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return request(`/api/evaluation/run-retrieval${qs ? `?${qs}` : ''}`, { method: 'POST' });
  },
  runE2EEval: (provider, model) => {
    const qs = new URLSearchParams();
    if (provider) qs.set('provider', provider);
    if (model) qs.set('model', model);
    return request(`/api/evaluation/run-e2e?${qs.toString()}`, { method: 'POST' });
  },
  getObservability: () => request('/api/evaluation/observability'),
  getSettings: () => request('/api/settings'),
  updateSettings: (data) =>
    request('/api/settings', {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
};
