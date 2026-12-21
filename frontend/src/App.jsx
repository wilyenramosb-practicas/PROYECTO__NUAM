import React, { useState, useEffect, useCallback, useRef } from 'react';
import TaxDataGrid from './components/TaxDataGrid';
import CsvUploadModal from './components/CsvUploadModal';
import ManualEntryModal from './components/ManualEntryModal';
import LoginModal from './components/LoginModal';
import AdminDashboard from './components/AdminDashboard';
import AuditLogPanel from './components/AuditLogPanel';
import {
  getCalificacionesApi,
  createCalificacionApi,
  updateCalificacionApi,
  deleteCalificacionApi,
  logoutApi,
  refreshTokenApi,
} from './services/api';

const SESSION_USER_KEY = 'nuam_session_user';
const LOGGED_OUT_FLAG = 'nuam_logged_out';

function limpiarStorageSesion({ marcarLogout = false } = {}) {
  try {
    sessionStorage.removeItem(SESSION_USER_KEY);
    sessionStorage.removeItem('token');
    sessionStorage.removeItem('usuario');
    sessionStorage.removeItem('rol');
    localStorage.removeItem('token');
    localStorage.removeItem('usuario');
    localStorage.removeItem('rol');
    if (marcarLogout) {
      sessionStorage.setItem(LOGGED_OUT_FLAG, '1');
    }
  } catch {
    // Ignorar errores de almacenamiento si el navegador los bloquea
  }
}

export default function App() {
  const [currentUser, setCurrentUser] = useState(() => {
    try {
      const saved = sessionStorage.getItem(SESSION_USER_KEY);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  const [isCheckingSession, setIsCheckingSession] = useState(() => {
    try {
      const tieneUsuario = Boolean(sessionStorage.getItem(SESSION_USER_KEY));
      const cerroSesion = sessionStorage.getItem(LOGGED_OUT_FLAG) === '1';
      return !tieneUsuario && !cerroSesion;
    } catch {
      return false;
    }
  });

  const [isCsvModalOpen, setIsCsvModalOpen] = useState(false);
  const [isManualModalOpen, setIsManualModalOpen] = useState(false);
  const [dataGridRows, setDataGridRows] = useState([]);
  const [auditorTab, setAuditorTab] = useState('calificaciones');
  const [filtros] = useState({
    mercado: 'Acciones',
    ejercicio: '2026',
  });

  const rehidratacionIniciada = useRef(false);

  const handleLoginSuccess = useCallback((user) => {
    const nombreUsuario = user?.usuario || user?.username || user?.nombre || '';
    const rolUsuario = user?.rol || user?.role || '';
    const accessToken = user?.access_token || user?.token || '';

    const usuarioNormalizado = {
      ...user,
      usuario: nombreUsuario,
      username: user?.username || nombreUsuario,
      nombre: user?.nombre || nombreUsuario,
      rol: rolUsuario,
      role: rolUsuario,
      token: accessToken,
    };

    setCurrentUser(usuarioNormalizado);
    try {
      sessionStorage.removeItem(LOGGED_OUT_FLAG);
      sessionStorage.setItem(SESSION_USER_KEY, JSON.stringify(usuarioNormalizado));
      if (accessToken) sessionStorage.setItem('token', accessToken);
      if (nombreUsuario) sessionStorage.setItem('usuario', nombreUsuario);
      if (rolUsuario) sessionStorage.setItem('rol', rolUsuario);
    } catch {
      // Ignorar errores de almacenamiento si el navegador los bloquea
    }
  }, []);

  const limpiarEstadoLocal = useCallback(({ marcarLogout = false } = {}) => {
    limpiarStorageSesion({ marcarLogout });
    setCurrentUser(null);
    setDataGridRows([]);
    setAuditorTab('calificaciones');
    setIsCsvModalOpen(false);
    setIsManualModalOpen(false);
  }, []);

  const handleLogout = useCallback(async () => {
    try {
      await logoutApi();
    } catch {
      // Ignorar error de red al salir
    }
    limpiarEstadoLocal({ marcarLogout: true });
  }, [limpiarEstadoLocal]);

  const manejarErrorSesion = useCallback(
    (error, mensajeFallback) => {
      if (error?.status === 401) {
        limpiarEstadoLocal({ marcarLogout: true });
        alert('Tu sesión venció o fue revocada. Inicia sesión nuevamente.');
        return true;
      }
      if (mensajeFallback) {
        alert(mensajeFallback);
      }
      return false;
    },
    [limpiarEstadoLocal]
  );

  // Rehidratar sesión al montar solo si no hay usuario y no se cerró sesión explícitamente
  useEffect(() => {
    let mounted = true;

    const timeoutId = setTimeout(() => {
      if (mounted) setIsCheckingSession(false);
    }, 5000);

    async function rehidratarSesion() {
      if (currentUser) {
        if (mounted) setIsCheckingSession(false);
        clearTimeout(timeoutId);
        return;
      }

      let cerroSesion = false;
      try {
        cerroSesion = sessionStorage.getItem(LOGGED_OUT_FLAG) === '1';
      } catch {
        cerroSesion = false;
      }

      if (cerroSesion) {
        if (mounted) setIsCheckingSession(false);
        clearTimeout(timeoutId);
        return;
      }

      try {
        const refreshed = await refreshTokenApi();
        const nuevoToken = refreshed?.access_token || refreshed?.token;
        const usuario = refreshed?.usuario || refreshed?.username || '';
        const rol = refreshed?.rol || refreshed?.role || '';

        if (mounted && nuevoToken && usuario) {
          handleLoginSuccess({
            usuario,
            username: usuario,
            nombre: usuario,
            rol,
            role: rol,
            token: nuevoToken,
          });
        } else if (mounted) {
          limpiarEstadoLocal({ marcarLogout: false });
        }
      } catch {
        if (mounted) limpiarEstadoLocal({ marcarLogout: false });
      } finally {
        clearTimeout(timeoutId);
        if (mounted) setIsCheckingSession(false);
      }
    }

    rehidratarSesion();

    return () => {
      mounted = false;
      clearTimeout(timeoutId);
    };
  }, [currentUser, handleLoginSuccess, limpiarEstadoLocal]);

  const cargarCalificaciones = useCallback(async () => {
    try {
      const data = await getCalificacionesApi();
      setDataGridRows(Array.isArray(data) ? data : []);
    } catch (error) {
      if (!manejarErrorSesion(error)) {
        console.error('Error al cargar calificaciones desde el backend:', error);
      }
    }
  }, [manejarErrorSesion]);

  // Cargar calificaciones desde Django al autenticarse (si no es Admin)
  useEffect(() => {
    if (currentUser && currentUser.rol !== 'Administrador') {
      setAuditorTab('calificaciones');
      cargarCalificaciones();
    }
  }, [currentUser, cargarCalificaciones]);

  if (isCheckingSession) {
    return (
      <div className="min-vh-100 d-flex align-items-center justify-content-center bg-light">
        <div className="text-center">
          <div className="spinner-border text-warning mb-2" role="status" />
          <div className="small text-muted">Verificando sesión...</div>
        </div>
      </div>
    );
  }

  if (!currentUser) {
    return <LoginModal onLogin={handleLoginSuccess} />;
  }

  if (currentUser.rol === 'Administrador') {
    return <AdminDashboard currentUser={currentUser} onLogout={handleLogout} />;
  }

  const rol = currentUser.rol;

  const handleAddManualRow = async (nuevaFila) => {
    try {
      const dataGuardada = await createCalificacionApi(nuevaFila);
      if (dataGuardada && typeof dataGuardada === 'object' && dataGuardada.id) {
        setDataGridRows((prev) => [dataGuardada, ...prev]);
      }
      alert('Registro creado exitosamente en la base de datos.');
      await cargarCalificaciones();
    } catch (error) {
      manejarErrorSesion(error, 'Error al registrar la calificación manual en Django.');
    }
  };

  const handleProcessBulkUpload = async () => {
    await cargarCalificaciones();
  };

  const handleDeleteRow = async (id) => {
    try {
      await deleteCalificacionApi(id);
      setDataGridRows((prev) => prev.filter((row) => row.id !== id));
      alert('Registro eliminado exitosamente.');
    } catch (error) {
      manejarErrorSesion(error, 'Error al eliminar el registro.');
    }
  };

  const handleUpdateRow = async (siiData) => {
    try {
      await updateCalificacionApi(siiData.rowId, {
        montos: siiData.montos,
        factores: siiData.factores,
      });
      await cargarCalificaciones();
    } catch (error) {
      manejarErrorSesion(error, 'Error al actualizar los factores en el servidor.');
    }
  };

  return (
    <div className="min-vh-100 bg-light">
      <header className="bg-white border-bottom shadow-sm mb-4">
        <div className="container py-3 d-flex justify-content-between align-items-center">
          <div className="d-flex align-items-center gap-3">
            <div
              className="bg-naranja rounded-3 d-flex align-items-center justify-content-center font-weight-bold fs-4 text-white shadow-sm"
              style={{ width: '42px', height: '42px' }}
            >
              N
            </div>
            <div>
              <h1 className="h4 mb-0 font-weight-bold text-dark">Módulo DJ1948</h1>
              <small className="text-muted">Plataforma de Calificación Tributaria y Bursátil</small>
            </div>
          </div>

          <div className="d-flex align-items-center gap-3">
            <div className="text-end">
              <span className="d-block fw-bold text-dark small">{currentUser.nombre}</span>
              <span className="badge bg-secondary" style={{ fontSize: '10px' }}>
                Rol: {rol}
              </span>
            </div>

            <div className="d-flex gap-2">
              {rol === 'Corredor' && (
                <>
                  <button
                    onClick={() => setIsManualModalOpen(true)}
                    className="btn btn-outline-dark btn-sm shadow-sm"
                  >
                    + Ingreso Manual
                  </button>
                  <button
                    onClick={() => setIsCsvModalOpen(true)}
                    className="btn btn-naranja btn-sm shadow-sm"
                  >
                    + Cargar Archivo Masivo
                  </button>
                </>
              )}

              <button onClick={handleLogout} className="btn btn-outline-danger btn-sm">
                Salir
              </button>
            </div>
          </div>
        </div>
      </header>

      <main className="container pb-5">
        {rol === 'Auditor' && (
          <>
            <div className="alert alert-warning py-2 mb-3 shadow-sm" role="alert">
              <strong>Modo Auditor de Compliance Activo:</strong> Acceso exclusivo en{' '}
              <span className="badge bg-dark text-white">Solo Lectura</span> sincronizado con Django.
            </div>

            <ul className="nav nav-tabs mb-3">
              <li className="nav-item">
                <button
                  type="button"
                  className={`nav-link fw-semibold ${auditorTab === 'calificaciones' ? 'active' : ''}`}
                  onClick={() => setAuditorTab('calificaciones')}
                >
                  Calificaciones Tributarias
                </button>
              </li>
              <li className="nav-item">
                <button
                  type="button"
                  className={`nav-link fw-semibold ${auditorTab === 'bitacora' ? 'active' : ''}`}
                  onClick={() => setAuditorTab('bitacora')}
                >
                  Bitácora de Movimientos
                </button>
              </li>
            </ul>
          </>
        )}

        {rol === 'Auditor' && auditorTab === 'bitacora' ? (
          <AuditLogPanel />
        ) : (
          <TaxDataGrid
            rows={dataGridRows}
            onDeleteRow={handleDeleteRow}
            onUpdateRow={handleUpdateRow}
            isAuditor={rol === 'Auditor'}
          />
        )}
      </main>

      <ManualEntryModal
        isOpen={isManualModalOpen}
        onClose={() => setIsManualModalOpen(false)}
        onAddManualRow={handleAddManualRow}
        currentEjercicio={filtros.ejercicio}
        currentMercado={filtros.mercado}
      />

      <CsvUploadModal
        isOpen={isCsvModalOpen}
        onClose={() => setIsCsvModalOpen(false)}
        onProcessBulkUpload={handleProcessBulkUpload}
      />
    </div>
  );
}