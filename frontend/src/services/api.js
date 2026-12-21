export const API_URL = 'http://localhost:8000/api';

function setAccessTokenStorage(token) {
  if (!token) return;
  try {
    sessionStorage.setItem('token', token);
  } catch {
    // Ignorar si el navegador bloquea storage
  }
}

function limpiarTokenStorage() {
  try {
    sessionStorage.removeItem('token');
  } catch {
    // Ignorar si el navegador bloquea storage
  }
}

export const getHeaders = (tokenOverride = null) => {
  const token = tokenOverride || sessionStorage.getItem('token');

  let storedUser = null;
  try {
    const rawUser =
      sessionStorage.getItem('nuam_session_user') ||
      sessionStorage.getItem('user') ||
      sessionStorage.getItem('currentUser');
    if (rawUser) storedUser = JSON.parse(rawUser);
  } catch {
    storedUser = null;
  }

  const usuario =
    sessionStorage.getItem('usuario') ||
    sessionStorage.getItem('username') ||
    sessionStorage.getItem('nombre') ||
    storedUser?.usuario ||
    storedUser?.username ||
    storedUser?.nombre ||
    '';

  const rol =
    sessionStorage.getItem('rol') ||
    sessionStorage.getItem('role') ||
    storedUser?.rol ||
    storedUser?.role ||
    '';

  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(usuario ? { 'X-User-Name': usuario } : {}),
    ...(rol ? { 'X-User-Role': rol } : {}),
  };
};

// 1. AUTENTICACIÓN
export async function loginApi(credentials) {
  const response = await fetch(`${API_URL}/login/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(credentials),
  });

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const err = new Error(data?.error || 'Error en autenticación');
    err.status = response.status;
    if (data && typeof data === 'object') {
      err.data = data;
    }
    throw err;
  }

  const accessToken = data?.access_token || data?.token;
  setAccessTokenStorage(accessToken);

  return data;
}

export async function logoutApi() {
  try {
    const response = await fetch(`${API_URL}/logout/`, {
      method: 'POST',
      headers: getHeaders(),
      credentials: 'include',
    });
    return response.ok;
  } finally {
    limpiarTokenStorage();
  }
}

export async function refreshTokenApi() {
  const response = await fetch(`${API_URL}/token/refresh/`, {
    method: 'POST',
    credentials: 'include',
  });
  if (!response.ok) {
    if (response.status === 401) {
      limpiarTokenStorage();
    }
    return null;
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    return null;
  }

  const accessToken = data?.access_token || data?.token;
  setAccessTokenStorage(accessToken);

  return data;
}

// Helper interno: evita múltiples llamadas simultáneas a /api/token/refresh/
let refreshInFlight = null;

async function renovarAccessTokenUnaVez() {
  if (!refreshInFlight) {
    refreshInFlight = refreshTokenApi()
      .then((data) => data?.access_token || data?.token || null)
      .catch(() => null)
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

async function apiFetch(path, options = {}, retry = true) {
  const hasBody = options.body !== undefined && options.body !== null;
  const headers = {
    ...(hasBody ? { 'Content-Type': 'application/json' } : {}),
    ...getHeaders(),
    ...(options.headers || {}),
  };

  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  });

  if (response.status === 401 && retry) {
    let errBody = null;
    try {
      errBody = await response.clone().json();
    } catch {
      errBody = null;
    }

    const code = errBody?.code;
    const debeRenovar =
      code === 'token_expired' ||
      code === 'token_invalid' ||
      code === 'token_missing' ||
      !code;

    if (debeRenovar) {
      const nuevoToken = await renovarAccessTokenUnaVez();
      if (nuevoToken) {
        const retryHeaders = {
          ...(hasBody ? { 'Content-Type': 'application/json' } : {}),
          ...getHeaders(nuevoToken),
          ...(options.headers || {}),
        };
        return fetch(`${API_URL}${path}`, {
          ...options,
          headers: retryHeaders,
          credentials: 'include',
        });
      }
    }
  }

  return response;
}

async function parseJsonSafe(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

// 2. CALIFICACIONES TRIBUTARIAS
export async function getCalificacionesApi() {
  const response = await apiFetch('/calificaciones/');
  if (!response.ok) {
    const data = await parseJsonSafe(response);
    const err = new Error(data?.error || 'Error al cargar calificaciones');
    err.status = response.status;
    err.data = data;
    throw err;
  }
  return response.json();
}

export async function createCalificacionApi(data) {
  const response = await apiFetch('/calificaciones/', {
    method: 'POST',
    body: JSON.stringify(data),
  });
  const body = await parseJsonSafe(response);
  if (!response.ok) {
    const err = new Error(body?.error || 'Error al crear calificación');
    err.status = response.status;
    err.data = body;
    err.fieldErrors = body;
    throw err;
  }
  return body;
}

export async function updateCalificacionApi(id, data) {
  const response = await apiFetch(`/calificaciones/${encodeURIComponent(id)}/`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });
  const body = await parseJsonSafe(response);
  if (!response.ok) {
    const err = new Error(body?.error || 'Error al actualizar calificación');
    err.status = response.status;
    err.data = body;
    err.fieldErrors = body;
    throw err;
  }
  return body;
}

export async function deleteCalificacionApi(id) {
  const response = await apiFetch(`/calificaciones/${encodeURIComponent(id)}/`, {
    method: 'DELETE',
  });
  if (!response.ok) {
    const body = await parseJsonSafe(response);
    const err = new Error(body?.error || 'Error al eliminar calificación');
    err.status = response.status;
    err.data = body;
    throw err;
  }
  return true;
}

// 3. GESTIÓN DE USUARIOS (ADMIN / RBAC)
export async function getUsuariosApi() {
  const response = await apiFetch('/usuarios/');
  if (!response.ok) {
    const body = await parseJsonSafe(response);
    const err = new Error(body?.error || 'Error al cargar usuarios');
    err.status = response.status;
    err.data = body;
    throw err;
  }
  return response.json();
}

export async function createUsuarioApi(userData) {
  const response = await apiFetch('/usuarios/', {
    method: 'POST',
    body: JSON.stringify(userData),
  });

  const data = await parseJsonSafe(response);

  if (!response.ok) {
    const err = new Error(data?.error || 'Error al crear usuario');
    err.status = response.status;
    if (data && typeof data === 'object') {
      err.data = data;
      err.fieldErrors = data;
    }
    throw err;
  }

  return data;
}

export async function updateUsuarioApi(id, userData) {
  const response = await apiFetch(`/usuarios/${encodeURIComponent(id)}/`, {
    method: 'PATCH',
    body: JSON.stringify(userData),
  });
  const body = await parseJsonSafe(response);
  if (!response.ok) {
    const err = new Error(body?.error || 'Error al actualizar usuario');
    err.status = response.status;
    err.data = body;
    throw err;
  }
  return body;
}

export async function deleteUsuarioApi(identifier) {
  const response = await apiFetch(`/usuarios/${encodeURIComponent(identifier)}/`, {
    method: 'DELETE',
  });

  if (!response.ok) {
    const errData = (await parseJsonSafe(response)) || {};
    const error = new Error(errData?.error || 'Error al eliminar usuario');
    error.status = response.status;
    error.data = errData;
    throw error;
  }

  return (await parseJsonSafe(response)) || {};
}

// 4. BITÁCORA DE AUDITORÍA
export async function getAuditoriaApi() {
  const response = await apiFetch('/auditoria/', {
    cache: 'no-store',
  });

  const rawText = await response.text();
  let data = null;

  try {
    data = rawText ? JSON.parse(rawText) : [];
  } catch {
    throw new Error(
      `La ruta ${API_URL}/auditoria/ respondió con formato no JSON (HTTP ${response.status}).`
    );
  }

  if (!response.ok) {
    const err = new Error(
      data?.error || data?.detail || `Error HTTP ${response.status} al cargar bitácora`
    );
    err.status = response.status;
    err.data = data;
    throw err;
  }

  return data;
}