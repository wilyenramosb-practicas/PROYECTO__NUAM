import React, { useState, useEffect } from 'react';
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
  logoutApi 
} from './services/api';

const SESSION_USER_KEY = 'nuam_session_user';

export default function App() {
  const [currentUser, setCurrentUser] = useState(() => {
    try {
      const saved = sessionStorage.getItem(SESSION_USER_KEY);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [isCsvModalOpen, setIsCsvModalOpen] = useState(false);
  const [isManualModalOpen, setIsManualModalOpen] = useState(false);
  const [dataGridRows, setDataGridRows] = useState([]);
  const [auditorTab, setAuditorTab] = useState('calificaciones');
  const [filtros, setFiltros] = useState({
    mercado: 'Acciones',
    ejercicio: '2026'
  });

  // Cargar calificaciones desde Django al autenticarse (si no es Admin)
  useEffect(() => {
    if (currentUser && currentUser.rol !== 'Administrador') {
      setAuditorTab('calificaciones');
      cargarCalificaciones();
    }
  }, [currentUser]);

  const cargarCalificaciones = async () => {
    try {
      const data = await getCalificacionesApi();
      setDataGridRows(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("Error al cargar calificaciones desde el backend:", error);
    }
  };

  const handleLoginSuccess = (user) => {
    setCurrentUser(user);
    try {
      sessionStorage.setItem(SESSION_USER_KEY, JSON.stringify(user));
      if (user?.token) {
        sessionStorage.setItem('token', user.token);
      }
      const nombreUsuario = user?.usuario || user?.username || '';
      const rolUsuario = user?.rol || user?.role || '';
      if (nombreUsuario) {
        sessionStorage.setItem('usuario', nombreUsuario);
      }
      if (rolUsuario) {
        sessionStorage.setItem('rol', rolUsuario);
      }
    } catch {
      // Ignorar errores de almacenamiento si el navegador los bloquea
    }
  };

  const handleLogout = async () => {
    try {
      await logoutApi();
    } catch (e) {
      // Ignorar error de red al salir
    }
    sessionStorage.removeItem(SESSION_USER_KEY);
    sessionStorage.removeItem('token');
    sessionStorage.removeItem('usuario');
    sessionStorage.removeItem('rol');
    localStorage.removeItem('token');
    localStorage.removeItem('usuario');
    localStorage.removeItem('rol');
    setCurrentUser(null);
    setDataGridRows([]);
    setAuditorTab('calificaciones');
  };

  // Si no hay usuario autenticado, mostramos el Login
  if (!currentUser) {
    return <LoginModal onLogin={handleLoginSuccess} />;
  }

  // Si el usuario es Administrador, cargamos su panel de gestión corporativa RBAC
  if (currentUser.rol === 'Administrador') {
    return <AdminDashboard currentUser={currentUser} onLogout={handleLogout} />;
  }

  const rol = currentUser.rol;

  // Registrar CREACIÓN Manual (Activo No Inscrito)
  const handleAddManualRow = async (nuevaFila) => {
    try {
      const dataGuardada = await createCalificacionApi(nuevaFila);
      setDataGridRows([dataGuardada, ...dataGridRows]);
      alert("Registro creado exitosamente en la base de datos.");
      cargarCalificaciones();
    } catch (error) {
      alert("Error al registrar la calificación manual en Django.");
    }
  };

  // Refrescar grilla tras la ingesta masiva CSV (HU-04)
  const handleProcessBulkUpload = async () => {
    await cargarCalificaciones();
  };

  // Registrar ELIMINACIÓN
  const handleDeleteRow = async (id) => {
    try {
      await deleteCalificacionApi(id);
      setDataGridRows(dataGridRows.filter(row => row.id !== id));
      alert("Registro eliminado exitosamente.");
    } catch (error) {
      alert("Error al eliminar el registro.");
    }
  };

  // Registrar MODIFICACIÓN de Montos y Factores SII
  const handleUpdateRow = async (siiData) => {
    try {
      await updateCalificacionApi(siiData.rowId, {
        montos: siiData.montos,
        factores: siiData.factores
      });
      cargarCalificaciones();
    } catch (error) {
      alert("Error al actualizar los factores en el servidor.");
    }
  };

  return (
    <div className="min-vh-100 bg-light">
      {/* HEADER PRINCIPAL */}
      <header className="bg-white border-bottom shadow-sm mb-4">
        <div className="container py-3 d-flex justify-content-between align-items-center">
          <div className="d-flex align-items-center gap-3">
            <div className="bg-naranja rounded-3 d-flex align-items-center justify-content-center font-weight-bold fs-4 text-white shadow-sm" style={{ width: '42px', height: '42px' }}>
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
              <span className="badge bg-secondary" style={{ fontSize: '10px' }}>Rol: {rol}</span>
            </div>

            <div className="d-flex gap-2">
              {rol === 'Corredor' && (
                <>
                  <button onClick={() => setIsManualModalOpen(true)} className="btn btn-outline-dark btn-sm shadow-sm">
                    + Ingreso Manual
                  </button>
                  <button onClick={() => setIsCsvModalOpen(true)} className="btn btn-naranja btn-sm shadow-sm">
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

      {/* CUERPO PRINCIPAL */}
      <main className="container pb-5">
        {rol === 'Auditor' && (
          <>
            <div className="alert alert-warning py-2 mb-3 shadow-sm" role="alert">
              <strong>Modo Auditor de Compliance Activo:</strong> Acceso exclusivo en <span className="badge bg-dark text-white">Solo Lectura</span> sincronizado con Django.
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

        {/* CONTENIDO PRINCIPAL */}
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

      {/* MODALES DE ACCIÓN */}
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