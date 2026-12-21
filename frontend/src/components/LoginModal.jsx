import React, { useState } from 'react';
import { loginApi } from '../services/api';

export default function LoginModal({ onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null); // { mensaje: '', tipo: 'danger' | 'warning' }
  const [bloqueado, setBloqueado] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleUsernameChange = (e) => {
    setUsername(e.target.value);
    if (bloqueado) setBloqueado(false);
    if (error) setError(null);
  };

  const handlePasswordChange = (e) => {
    setPassword(e.target.value);
    if (error) setError(null);
  };

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    const usuarioLimpio = username.trim();

    try {
      // La cookie HttpOnly persistente (nuam_refresh_token) viaja vía credentials: 'include'
      const data = await loginApi({ username: usuarioLimpio, password });

      setBloqueado(false);

      const accessToken = data?.access_token || data?.token || '';
      const usuarioFinal = data?.usuario || data?.username || usuarioLimpio;
      const rolFinal = data?.rol || data?.role || 'Corredor';

      if (accessToken) {
        try {
          sessionStorage.setItem('token', accessToken);
        } catch {
          // Ignorar si el navegador bloquea storage
        }
      }

      onLogin({
        ...data,
        nombre: data?.nombre || usuarioFinal,
        usuario: usuarioFinal,
        username: data?.username || usuarioFinal,
        rol: rolFinal,
        role: rolFinal,
        token: accessToken,
        access_token: accessToken,
      });
    } catch (err) {
      const info = err?.data;

      if (info?.bloqueado || err?.status === 429) {
        setBloqueado(true);
        setError({
          mensaje:
            info?.error ||
            'Demasiados intentos fallidos. Cuenta bloqueada temporalmente.',
          tipo: 'danger',
        });
      } else if (info?.desactivado || err?.status === 403) {
        setError({
          mensaje:
            info?.error ||
            'Esta cuenta se encuentra desactivada. Contacta al administrador.',
          tipo: 'warning',
        });
      } else {
        setError({
          mensaje:
            info?.error ||
            err?.message ||
            'Credenciales incorrectas o error de conexión con el servidor.',
          tipo: 'warning',
        });
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal show d-block fade" tabIndex="-1" style={{ backgroundColor: '#0f172a' }}>
      <div className="modal-dialog modal-dialog-centered">
        <div className="modal-content border-0 shadow-lg rounded-4 overflow-hidden">
          <div className="modal-header bg-dark text-white py-4 text-center d-block">
            <div
              className="bg-naranja rounded-3 d-inline-flex align-items-center justify-content-center font-weight-bold fs-3 text-white mb-2 shadow-sm"
              style={{ width: '50px', height: '50px' }}
            >
              N
            </div>
            <h4 className="modal-title h5 font-weight-bold mb-0">Nuam</h4>
            <small className="text-white-50">Autenticación</small>
          </div>

          <form onSubmit={handleLoginSubmit}>
            <div className="modal-body p-4 bg-light">
              {error && (
                <div className={`alert alert-${error.tipo} py-2 small mb-3`} role="alert">
                  {error.mensaje}
                </div>
              )}

              <div className="mb-3">
                <label className="form-label small fw-bold text-muted">Nombre de Usuario</label>
                <input
                  type="text"
                  className="form-control form-control-sm"
                  value={username}
                  onChange={handleUsernameChange}
                  required
                  placeholder="Ej. wil, demian, nico"
                />
              </div>

              <div className="mb-3">
                <label className="form-label small fw-bold text-muted">Contraseña</label>
                <input
                  type="password"
                  className="form-control form-control-sm"
                  value={password}
                  onChange={handlePasswordChange}
                  required
                  placeholder="••••••••"
                />
              </div>
            </div>

            <div className="modal-footer bg-white py-3">
              <button
                type="submit"
                disabled={loading || bloqueado}
                className="btn btn-naranja w-100 py-2 fw-bold shadow-sm"
              >
                {loading
                  ? 'Validando con Django...'
                  : bloqueado
                  ? 'Acceso bloqueado temporalmente'
                  : 'Iniciar Sesión'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}