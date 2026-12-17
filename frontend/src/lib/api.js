const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

const TOKEN_KEY = 'trippix_token';
const USER_KEY = 'trippix_user';

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY) || '';
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setAuthSession(token, user) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearAuthSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function extractTripCode(rawInput) {
  const trimmed = (rawInput || '').trim();
  if (!trimmed) return '';
  const joinMatch = trimmed.match(/\/join\/([A-Za-z0-9_-]+)/i);
  if (joinMatch && joinMatch[1]) {
    return joinMatch[1].toUpperCase();
  }
  if (/^https?:\/\//i.test(trimmed)) {
    const parts = trimmed.split('/').filter(Boolean);
    return (parts[parts.length - 1] || '').toUpperCase();
  }
  return trimmed.toUpperCase();
}

export function resolveMediaUrl(url) {
  if (!url) return '';
  if (url.startsWith('http://') || url.startsWith('https://') || url.startsWith('blob:') || url.startsWith('data:')) {
    return url;
  }
  return `${API_BASE}${url}`;
}

async function request(path, options = {}) {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) {
    return null;
  }

  const contentType = res.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await res.json() : await res.text();

  if (!res.ok) {
    const message =
      typeof data === 'object' && data !== null
        ? data.detail || data.message || 'Request failed'
        : data || `HTTP ${res.status}`;
    const err = new Error(message);
    err.status = res.status;
    err.data = data;
    throw err;
  }

  return data;
}

export function uploadWithProgress(path, formData, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE}${path}`);
    const token = getStoredToken();
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100), event.loaded, event.total);
      }
    };
    xhr.onload = () => {
      let parsed = null;
      try {
        parsed = JSON.parse(xhr.responseText);
      } catch {
        parsed = xhr.responseText;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(parsed);
      } else {
        const msg =
          typeof parsed === 'object' && parsed !== null
            ? parsed.detail || parsed.message || `Upload failed (${xhr.status})`
            : `Upload failed (${xhr.status})`;
        reject(new Error(msg));
      }
    };
    xhr.onerror = () => reject(new Error('Network error during upload'));
    xhr.send(formData);
  });
}

export const api = {
  // Auth
  adminLogin: (email, password) =>
    request('/api/auth/admin/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  adminRegister: (name, email, password) =>
    request('/api/auth/admin/register', {
      method: 'POST',
      body: JSON.stringify({ name, email, password }),
    }),
  participantRegister: (payload) =>
    request('/api/auth/participant/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  participantLogin: (email, password, tripCode) =>
    request('/api/auth/participant/login', {
      method: 'POST',
      body: JSON.stringify({ email, password, trip_code: tripCode || null }),
    }),
  me: () => request('/api/auth/me'),

  // Public Trip Lookup
  lookupTripByCode: (code) => request(`/api/trips/code/${encodeURIComponent(code)}`),

  // Admin Trips
  listTrips: () => request('/api/admin/trips'),
  createTrip: (payload) =>
    request('/api/admin/trips', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getTrip: (tripId) => request(`/api/admin/trips/${tripId}`),
  updateTrip: (tripId, payload) =>
    request(`/api/admin/trips/${tripId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteTrip: (tripId) =>
    request(`/api/admin/trips/${tripId}`, {
      method: 'DELETE',
    }),
  regenerateTripCode: (tripId) =>
    request(`/api/admin/trips/${tripId}/regenerate-code`, {
      method: 'POST',
    }),

  // Admin Photos
  listTripPhotos: (tripId) => request(`/api/admin/trips/${tripId}/photos`),
  uploadTripPhotos: (tripId, files, onProgress) => {
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    return uploadWithProgress(`/api/admin/trips/${tripId}/photos`, fd, onProgress);
  },
  deleteTripPhoto: (tripId, photoId) =>
    request(`/api/admin/trips/${tripId}/photos/${photoId}`, {
      method: 'DELETE',
    }),

  // Admin AI Processing & Review
  startAIProcessing: (tripId, payload = {}) =>
    request(`/api/admin/trips/${tripId}/ai/process`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getAIStatus: (tripId) => request(`/api/admin/trips/${tripId}/ai/status`),
  listAIReviewQueue: (tripId, statusFilter = '') =>
    request(`/api/admin/trips/${tripId}/ai/reviews${statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : ''}`),
  reviewMatch: (tripId, matchId, decision) =>
    request(`/api/admin/trips/${tripId}/ai/reviews/${matchId}`, {
      method: 'POST',
      body: JSON.stringify({ decision }),
    }),

  // Admin Participants
  listTripParticipants: (tripId) => request(`/api/admin/trips/${tripId}/participants`),
  deleteTripParticipant: (tripId, participantId) =>
    request(`/api/admin/trips/${tripId}/participants/${participantId}`, {
      method: 'DELETE',
    }),

  // Participant Flow
  listMyTrips: () => request('/api/participant/trips'),
  joinTripWithCode: (tripCode, consentGiven) =>
    request('/api/participant/join-trip', {
      method: 'POST',
      body: JSON.stringify({ trip_code: tripCode, consent_given: consentGiven }),
    }),
  uploadSelfie: (tripId, file, consentGiven, onProgress) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('consent_given', String(Boolean(consentGiven)));
    return uploadWithProgress(`/api/participant/trips/${tripId}/selfie`, fd, onProgress);
  },
  getPersonalGallery: (tripId, page = null, limit = null) => {
    const params = new URLSearchParams();
    if (page != null) params.set('page', String(page));
    if (limit != null) params.set('limit', String(limit));
    const qs = params.toString();
    return request(`/api/participant/trips/${tripId}/gallery${qs ? `?${qs}` : ''}`);
  },
  getPhotoDetail: (tripId, photoId) => request(`/api/participant/trips/${tripId}/photos/${photoId}`),
  reportIncorrectMatch: (tripId, photoId, reason) =>
    request(`/api/participant/trips/${tripId}/photos/${photoId}/report`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  getDownloadCenter: (tripId) => request(`/api/participant/trips/${tripId}/downloads`),
  downloadWithProgress: async (path, options = {}, onProgress = null) => {
    const token = getStoredToken();
    const headers = new Headers(options.headers || {});
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    if (!res.ok) {
      const text = await res.text();
      let msg = 'Download failed';
      try {
        msg = JSON.parse(text).detail || msg;
      } catch {}
      throw new Error(msg);
    }

    const totalHeader = res.headers.get('content-length');
    const totalBytes = totalHeader ? parseInt(totalHeader, 10) : 0;

    if (!res.body || !onProgress) {
      const blob = await res.blob();
      if (onProgress) onProgress({ percent: 100, loadedBytes: blob.size, totalBytes: blob.size });
      return blob;
    }

    const reader = res.body.getReader();
    const chunks = [];
    let loadedBytes = 0;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      loadedBytes += value.byteLength;
      const percent = totalBytes > 0 ? Math.min(100, Math.round((loadedBytes / totalBytes) * 100)) : null;
      onProgress({ percent, loadedBytes, totalBytes });
    }

    onProgress({ percent: 100, loadedBytes, totalBytes: totalBytes || loadedBytes });
    const mime = res.headers.get('content-type') || 'application/octet-stream';
    return new Blob(chunks, { type: mime });
  },
  downloadPhotoBlob: (tripId, photoId, onProgress = null) =>
    api.downloadWithProgress(
      `/api/participant/trips/${tripId}/photos/${photoId}/download`,
      { method: 'GET' },
      onProgress
    ),
  downloadZipBlob: (tripId, photoIds = null, onProgress = null) =>
    api.downloadWithProgress(
      `/api/participant/trips/${tripId}/downloads/zip`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ photo_ids: photoIds }),
      },
      onProgress
    ),
  triggerBlobDownload: (blob, filename) => {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
  deleteFaceData: (tripId) =>
    request(`/api/participant/trips/${tripId}/face-data`, {
      method: 'DELETE',
    }),
  deleteAccount: () =>
    request('/api/participant/account', {
      method: 'DELETE',
    }),
};
