// Configuración de la API para conectar React con Django
const API_URL = 'http://localhost:8000/api';

// Función auxiliar para manejar las peticiones HTTP con el Token de autenticación
const getHeaders = () => {
    const token = localStorage.getItem('token');
    return {
    'Content-Type': 'application/json',
    ...(token ? { 'Authorization': `Token ${token}` } : {})
    };
};

// 1. AUTENTICACIÓN
export async function loginApi(credentials) {
    const response = await fetch(`${API_URL}/login/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(credentials)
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

    return data;
}

export async function logoutApi() {
    const response = await fetch(`${API_URL}/logout/`, {
    method: 'POST',
    headers: getHeaders()
    });
    return response.ok;
}

// 2. CALIFICACIONES TRIBUTARIAS
export async function getCalificacionesApi() {
    const response = await fetch(`${API_URL}/calificaciones/`, {
    headers: getHeaders()
    });
    if (!response.ok) throw new Error('Error al cargar calificaciones');
    return response.json();
}

export async function createCalificacionApi(data) {
    const response = await fetch(`${API_URL}/calificaciones/`, {
    method: 'POST',
    headers: getHeaders(),
    body: JSON.stringify(data)
    });
    if (!response.ok) throw new Error('Error al crear calificación');
    return response.json();
}

export async function updateCalificacionApi(id, data) {
    const response = await fetch(`${API_URL}/calificaciones/${id}/`, {
    method: 'PATCH',
    headers: getHeaders(),
    body: JSON.stringify(data)
    });
    if (!response.ok) throw new Error('Error al actualizar calificación');
    return response.json();
}

export async function deleteCalificacionApi(id) {
    const response = await fetch(`${API_URL}/calificaciones/${id}/`, {
    method: 'DELETE',
    headers: getHeaders()
    });
    if (!response.ok) throw new Error('Error al eliminar calificación');
    return true;
}

// 3. GESTIÓN DE USUARIOS (ADMIN / RBAC)
export async function getUsuariosApi() {
    const response = await fetch(`${API_URL}/usuarios/`, {
        headers: getHeaders()
    });
    if (!response.ok) throw new Error('Error al cargar usuarios');
    return response.json();
}

export async function createUsuarioApi(userData) {
    const response = await fetch(`${API_URL}/usuarios/`, {
        method: 'POST',
        headers: getHeaders(),
        body: JSON.stringify(userData)
    });

    let data = null;
    try {
        data = await response.json();
    } catch {
        data = null;
    }

    if (!response.ok) {
        const err = new Error(data?.error || 'Error al crear usuario');
        if (data && typeof data === 'object') {
            err.fieldErrors = data;
        }
        throw err;
    }

    return data;
}

export async function updateUsuarioApi(id, userData) {
    const response = await fetch(`${API_URL}/usuarios/${id}/`, {
        method: 'PATCH',
        headers: getHeaders(),
        body: JSON.stringify(userData)
    });
    if (!response.ok) throw new Error('Error al actualizar usuario');
    return response.json();
}