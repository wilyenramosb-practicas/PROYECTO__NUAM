import React, { useState } from 'react';
import { loginApi } from '../services/api';

export default function LoginModal({ onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      // Petición real al backend de Django
      const data = await loginApi({ username, password });
      
      // Guardamos el token en el navegador para autenticar peticiones futuras
      localStorage.setItem('token', data.token);

      // Iniciamos sesión pasando los datos reales devueltos por Django
      onLogin({
        nombre: data.nombre || username,
        rol: data.rol // 'Administrador', 'Corredor' o 'Auditor'
      });
    } catch (err) {
      setError('Credenciales incorrectas o error de conexión con el servidor de Django.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal show d-block fade" tabIndex="-1" style={{ backgroundColor: '#0f172a' }}>
      <div className="modal-dialog modal-dialog-centered">
        <div className="modal-content border-0 shadow-lg rounded-4 overflow-hidden">
          <div className="modal-header bg-dark text-white py-4 text-center d-block">
            <div className="bg-naranja rounded-3 d-inline-flex align-items-center justify-content-center font-weight-bold fs-3 text-white mb-2 shadow-sm" style={{ width: '50px', height: '50px' }}>
              N
            </div>
            <h4 className="modal-title h5 font-weight-bold mb-0">Módulo DJ1948 - Login</h4>
            <small className="text-white-50">Autenticación Segura Backend Django</small>
          </div>
          
          <form onSubmit={handleLoginSubmit}>
            <div className="modal-body p-4 bg-light">
              
              {error && (
                <div className="alert alert-danger py-2 small mb-3">
                  {error}
                </div>
              )}

              <div className="mb-3">
                <label className="form-label small fw-bold text-muted">Nombre de Usuario</label>
                <input
                  type="text"
                  className="form-control form-control-sm"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                  placeholder="Ej. admin, corredor o auditor"
                />
              </div>

              <div className="mb-3">
                <label className="form-label small fw-bold text-muted">Contraseña</label>
                <input
                  type="password"
                  className="form-control form-control-sm"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  placeholder="••••••••"
                />
              </div>

              <div className="p-2 bg-white rounded border small text-muted">
                <strong>Nota de Integración:</strong><br />
                Las credenciales se validan directamente contra la base de datos a través de Django REST Framework.
              </div>
            </div>

            <div className="modal-footer bg-white py-3">
              <button type="submit" disabled={loading} className="btn btn-naranja w-100 py-2 fw-bold shadow-sm">
                {loading ? 'Validando con Django...' : 'Iniciar Sesión'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}