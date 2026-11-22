import React, { useState, useEffect } from 'react';
import TaxDataGrid from './components/TaxDataGrid';
import CsvUploadModal from './components/CsvUploadModal';
import ManualEntryModal from './components/ManualEntryModal';
import LoginModal from './components/LoginModal';
import AdminDashboard from './components/AdminDashboard';
import { 
  getCalificacionesApi, 
  createCalificacionApi, 
  updateCalificacionApi, 
  deleteCalificacionApi, 
  logoutApi 
} from './services/api';

export default function App() {
  const [currentUser, setCurrentUser] = useState(null);
  const [isCsvModalOpen, setIsCsvModalOpen] = useState(false);
  const [isManualModalOpen, setIsManualModalOpen] = useState(false);
  const [dataGridRows, setDataGridRows] = useState([]);

  const [filtros, setFiltros] = useState({
    mercado: 'Acciones',
    ejercicio: '2026'
  });

  // Cargar calificaciones desde Django al autenticarse (si no es Admin)
  useEffect(() => {
    if (currentUser && currentUser.rol !== 'Administrador') {
      cargarCalificaciones();
    }
  }, [currentUser]);

  const cargarCalificaciones = async () => {
    try {
      const data = await getCalificacionesApi();
      setDataGridRows(data);
    } catch (error) {
      console.error("Error al cargar calificaciones desde el backend:", error);
    }
  };

  const handleLogout = async () => {
    try {
      await logoutApi();
    } catch (e) {
      // Ignorar error de red al salir
    }
    localStorage.removeItem('token');
    setCurrentUser(null);
    setDataGridRows([]);
  };

  // Si no hay usuario autenticado, mostramos el Login
  if (!currentUser) {
    return <LoginModal onLogin={(user) => setCurrentUser(user)} />;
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

  // Procesar Carga Masiva CSV (HU-04)
// Procesar Carga Masiva CSV (HU-04)
  const handleProcessBulkUpload = async (previewData) => {
    try {
      // Enviamos el arreglo completo de una sola vez
      const response = await fetch('/api/calificaciones/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(previewData)
      });

      if (response.ok) {
        alert("¡Carga masiva procesada e integrada correctamente!");
        cargarCalificaciones();
      } else {
        const errData = await response.json();
        console.error("Error del servidor en lote:", errData);
        alert("El servidor rechazó la carga masiva. Revisa la consola.");
      }
    } catch (error) {
      console.error("Error de red durante la ingesta masiva:", error);
      alert("Error de red al conectar con el servidor.");
    }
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
          <div className="alert alert-warning py-2 mb-4 shadow-sm" role="alert">
            <strong>Modo Auditor de Compliance Activo:</strong> Acceso exclusivo en <span className="badge bg-dark text-white">Solo Lectura</span> sincronizado con Django.
          </div>
        )}

        {/* GRILLA TRIBUTARIA */}
        <TaxDataGrid 
          rows={dataGridRows} 
          onDeleteRow={handleDeleteRow} 
          onUpdateRow={handleUpdateRow} 
          isAuditor={rol === 'Auditor'} 
        />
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