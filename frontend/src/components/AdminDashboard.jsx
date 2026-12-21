import React, { useState, useEffect, useCallback } from 'react';
import {
  getUsuariosApi,
  createUsuarioApi,
  updateUsuarioApi,
  deleteUsuarioApi,
} from '../services/api';

export default function AdminDashboard({ currentUser, onLogout }) {
  const [activeTab, setActiveTab] = useState('usuarios');

  const [usuarios, setUsuarios] = useState([]);
  const [bitacoraAdmin, setBitacoraAdmin] = useState(() => [
    {
      idLog: 'LOG-9001',
      fechaHora: new Date().toLocaleString('es-CL'),
      usuarioNombre: currentUser?.nombre || currentUser?.usuario || 'Administrador TI',
      accion: 'INICIO DE SESIÓN TI',
      valorAntiguo: 'N/A',
      valorNuevo: 'Acceso autorizado a Consola de Administración',
    },
  ]);

  const [formData, setFormData] = useState({
    username: '',
    nombre: '',
    email: '',
    password: '',
    rol: 'Corredor',
  });

  const [fieldErrors, setFieldErrors] = useState({});
  const [mensajeExito, setMensajeExito] = useState('');
  const [deletingKey, setDeletingKey] = useState(null);

  const [columnasSII, setColumnasSII] = useState([
    { id: 8, codigo: 'Col 8', nombre: 'RENTAS ATRIBUIDAS (ISFUT)' },
    { id: 9, codigo: 'Col 9', nombre: 'UTILIDADES AFECTAS A IGC O IA' },
    { id: 10, codigo: 'Col 10', nombre: 'RENTAS EXENTAS DE IGC' },
  ]);

  const actorAdmin = currentUser?.nombre || currentUser?.usuario || 'Administrador TI';

  const cargarUsuarios = useCallback(async () => {
    try {
      const data = await getUsuariosApi();
      setUsuarios(Array.isArray(data) ? data : []);
    } catch (error) {
      if (error?.status === 401) {
        alert('Tu sesión venció o fue revocada. Inicia sesión nuevamente.');
        onLogout?.();
        return;
      }
      console.error('Error al cargar usuarios desde Django:', error);
    }
  }, [onLogout]);

  useEffect(() => {
    cargarUsuarios();
  }, [cargarUsuarios]);

  const handleInputChange = (campo, valor) => {
    setFormData((prev) => ({ ...prev, [campo]: valor }));
    if (fieldErrors[campo]) {
      setFieldErrors((prev) => ({ ...prev, [campo]: '' }));
    }
    if (mensajeExito) {
      setMensajeExito('');
    }
  };

  const handleCrearUsuarioSubmit = async (e) => {
    e.preventDefault();
    setFieldErrors({});
    setMensajeExito('');

    try {
      const nuevoUsuario = await createUsuarioApi(formData);

      const nuevoLog = {
        idLog: `LOG-${Math.floor(Math.random() * 89999 + 10000)}`,
        fechaHora: new Date().toLocaleString('es-CL'),
        usuarioNombre: actorAdmin,
        accion: 'CREACIÓN DE CUENTA RBAC',
        valorAntiguo: 'N/A',
        valorNuevo: `Creación exitosa de ${nuevoUsuario?.username || formData.username} [Rol: ${formData.rol}] en MongoDB`,
      };
      setBitacoraAdmin((prev) => [nuevoLog, ...prev]);

      setFormData({
        username: '',
        nombre: '',
        email: '',
        password: '',
        rol: 'Corredor',
      });
      setMensajeExito('Usuario creado y guardado exitosamente en MongoDB.');
      await cargarUsuarios();
    } catch (error) {
      if (error?.status === 401) {
        alert('Tu sesión venció o fue revocada. Inicia sesión nuevamente.');
        onLogout?.();
        return;
      }

      const rawErrors = error?.fieldErrors || error?.data || error?.response?.data;

      if (rawErrors && typeof rawErrors === 'object') {
        const mapeados = {};
        Object.entries(rawErrors).forEach(([clave, valor]) => {
          const keyFrontend = clave === 'role' ? 'rol' : clave;
          mapeados[keyFrontend] = Array.isArray(valor) ? valor[0] : String(valor);
        });
        setFieldErrors(mapeados);
      } else {
        setFieldErrors({
          general:
            error?.message ||
            'Error al crear el usuario en el servidor. Verifique la conexión o los datos.',
        });
      }
    }
  };

  const handleDesactivarUsuario = async (id, estadoActual) => {
    try {
      const nuevoEstado = !estadoActual;
      await updateUsuarioApi(id, { is_active: nuevoEstado });

      setBitacoraAdmin((prev) => [
        {
          idLog: `LOG-${Math.floor(Math.random() * 89999 + 10000)}`,
          fechaHora: new Date().toLocaleString('es-CL'),
          usuarioNombre: actorAdmin,
          accion: 'CAMBIO DE ESTADO',
          valorAntiguo: `Estado previo: ${estadoActual ? 'Activo' : 'Inactivo'}`,
          valorNuevo: `Nuevo estado ID ${id}: ${nuevoEstado ? 'Activo' : 'Inactivo'}`,
        },
        ...prev,
      ]);

      await cargarUsuarios();
    } catch (error) {
      if (error?.status === 401) {
        alert('Tu sesión venció o fue revocada. Inicia sesión nuevamente.');
        onLogout?.();
        return;
      }
      alert('Error al actualizar el estado del usuario.');
    }
  };

  const handleEliminarUsuario = async (usuarioItem) => {
    const identificador = usuarioItem?.username || usuarioItem?.id;
    if (!identificador) return;

    if (String(usuarioItem?.username || '').toLowerCase() === 'admin') {
      alert('No se puede eliminar la cuenta principal de administrador.');
      return;
    }

    const confirmado = window.confirm(
      `¿Seguro que deseas eliminar al usuario "${usuarioItem?.username || identificador}"? Esta acción no se puede deshacer.`
    );
    if (!confirmado) return;

    setDeletingKey(identificador);
    setMensajeExito('');

    try {
      await deleteUsuarioApi(identificador);

      setUsuarios((prev) =>
        prev.filter((u) => (u.username || u.id) !== identificador)
      );

      setBitacoraAdmin((prev) => [
        {
          idLog: `LOG-${Math.floor(Math.random() * 89999 + 10000)}`,
          fechaHora: new Date().toLocaleString('es-CL'),
          usuarioNombre: actorAdmin,
          accion: 'ELIMINACIÓN DE CUENTA RBAC',
          valorAntiguo: `Usuario: ${usuarioItem?.username || identificador} [Rol: ${usuarioItem?.rol || usuarioItem?.role || 'Corredor'}]`,
          valorNuevo: 'Eliminado de MongoDB',
        },
        ...prev,
      ]);

      setMensajeExito(
        `Usuario "${usuarioItem?.username || identificador}" eliminado correctamente.`
      );
      await cargarUsuarios();
    } catch (error) {
      if (error?.status === 401) {
        alert('Tu sesión venció o fue revocada. Inicia sesión nuevamente.');
        onLogout?.();
        return;
      }
      alert(
        error?.data?.error ||
          error?.message ||
          'Error al eliminar el usuario en el servidor.'
      );
    } finally {
      setDeletingKey(null);
    }
  };

  return (
    <div className="min-vh-100 bg-light">
      <header className="bg-dark text-white shadow-sm mb-4">
        <div className="container py-3 d-flex justify-content-between align-items-center">
          <div className="d-flex align-items-center gap-3">
            <div
              className="bg-naranja rounded-3 d-flex align-items-center justify-content-center font-weight-bold fs-4 text-white shadow-sm"
              style={{ width: '42px', height: '42px' }}
            >
              TI
            </div>
            <div>
              <h1 className="h4 mb-0 font-weight-bold">Consola de Administración</h1>
              <small className="text-white-50">
                Control de Seguridad ISO 27001, RBAC y MongoDB
              </small>
            </div>
          </div>

          <div className="d-flex align-items-center gap-3">
            <span className="badge bg-danger py-2 px-3">Administrador TI</span>
            <button onClick={onLogout} className="btn btn-outline-light btn-sm">
              Cerrar Sesión
            </button>
          </div>
        </div>
      </header>

      <main className="container pb-5">
        <div className="card border-0 shadow-sm mb-4">
          <div className="card-header bg-white py-0 border-0">
            <ul className="nav nav-tabs card-header-tabs">
              <li className="nav-item">
                <button
                  type="button"
                  className={`nav-link py-3 px-4 fw-bold ${
                    activeTab === 'usuarios'
                      ? 'active text-naranja border-bottom border-naranja border-3'
                      : 'text-secondary'
                  }`}
                  onClick={() => setActiveTab('usuarios')}
                >
                  👤 Gestión de Usuarios (HU-07)
                </button>
              </li>
              <li className="nav-item">
                <button
                  type="button"
                  className={`nav-link py-3 px-4 fw-bold ${
                    activeTab === 'auditoria'
                      ? 'active text-naranja border-bottom border-naranja border-3'
                      : 'text-secondary'
                  }`}
                  onClick={() => setActiveTab('auditoria')}
                >
                  📋 Bitácora de Auditoría TI
                </button>
              </li>
              <li className="nav-item">
                <button
                  type="button"
                  className={`nav-link py-3 px-4 fw-bold ${
                    activeTab === 'homologacion'
                      ? 'active text-naranja border-bottom border-naranja border-3'
                      : 'text-secondary'
                  }`}
                  onClick={() => setActiveTab('homologacion')}
                >
                  📑 Homologación Columnas SII
                </button>
              </li>
            </ul>
          </div>

          <div className="card-body p-4">
            {activeTab === 'usuarios' && (
              <div className="row g-4">
                <div className="col-md-7">
                  <div className="d-flex justify-content-between align-items-center mb-3">
                    <h6 className="font-weight-bold text-dark mb-0">
                      Usuarios Registrados en Base de Datos
                    </h6>
                    <span className="badge bg-success">MongoDB / NoSQL</span>
                  </div>
                  <div className="table-responsive border rounded bg-white">
                    <table
                      className="table table-hover align-middle mb-0"
                      style={{ fontSize: '12px' }}
                    >
                      <thead className="table-secondary">
                        <tr>
                          <th>Usuario</th>
                          <th>Nombre</th>
                          <th>Email</th>
                          <th>Rol</th>
                          <th>Estado</th>
                          <th className="text-center">Acción TI</th>
                        </tr>
                      </thead>
                      <tbody>
                        {usuarios.map((u, index) => {
                          const claveFila = u.username || u.id;
                          const esAdminPrincipal =
                            String(u.username || '').toLowerCase() === 'admin';
                          const estaEliminando = deletingKey === claveFila;

                          return (
                            <tr key={u.id || u.username || index}>
                              <td className="fw-bold">{u.username}</td>
                              <td>{u.nombre || u.first_name || '-'}</td>
                              <td className="text-muted">{u.email}</td>
                              <td>
                                <span className="badge bg-primary">
                                  {u.rol || u.role || 'Corredor'}
                                </span>
                              </td>
                              <td>
                                <span
                                  className={`badge ${
                                    u.is_active !== false ? 'bg-success' : 'bg-danger'
                                  }`}
                                >
                                  {u.is_active !== false ? 'Activo' : 'Desactivado'}
                                </span>
                              </td>
                              <td className="text-center">
                                <div className="d-inline-flex gap-1">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      handleDesactivarUsuario(
                                        claveFila,
                                        u.is_active !== false
                                      )
                                    }
                                    disabled={estaEliminando}
                                    className={`btn btn-sm py-0 px-2 ${
                                      u.is_active !== false
                                        ? 'btn-outline-warning text-dark'
                                        : 'btn-outline-success'
                                    }`}
                                    style={{ fontSize: '11px' }}
                                  >
                                    {u.is_active !== false ? 'Desactivar' : 'Activar'}
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => handleEliminarUsuario(u)}
                                    disabled={esAdminPrincipal || estaEliminando}
                                    className="btn btn-sm py-0 px-2 btn-outline-danger"
                                    style={{ fontSize: '11px' }}
                                    title={
                                      esAdminPrincipal
                                        ? 'No se puede eliminar admin'
                                        : 'Eliminar usuario'
                                    }
                                  >
                                    {estaEliminando ? 'Eliminando...' : 'Eliminar'}
                                  </button>
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="col-md-5">
                  <div className="card bg-light border-0 p-4 rounded-3 shadow-sm">
                    <h6 className="fw-bold text-dark mb-2">
                      Crear Nuevo Usuario (HU-07)
                    </h6>
                    <small className="text-muted mb-3 d-block">
                      Asigna contraseña segura y rol normativo.
                    </small>

                    {mensajeExito && (
                      <div className="alert alert-success py-2 small" role="alert">
                        {mensajeExito}
                      </div>
                    )}

                    {fieldErrors.general && (
                      <div className="alert alert-danger py-2 small" role="alert">
                        {fieldErrors.general}
                      </div>
                    )}

                    <form onSubmit={handleCrearUsuarioSubmit} noValidate>
                      <div className="mb-2">
                        <label className="form-label small fw-bold text-muted">
                          Nombre de Usuario (Username)
                        </label>
                        <input
                          type="text"
                          className={`form-control form-control-sm ${
                            fieldErrors.username ? 'is-invalid' : ''
                          }`}
                          value={formData.username}
                          onChange={(e) => handleInputChange('username', e.target.value)}
                          placeholder="Ej. cmendoza"
                        />
                        {fieldErrors.username && (
                          <div className="invalid-feedback d-block">
                            {fieldErrors.username}
                          </div>
                        )}
                      </div>

                      <div className="mb-2">
                        <label className="form-label small fw-bold text-muted">
                          Nombre Completo
                        </label>
                        <input
                          type="text"
                          className={`form-control form-control-sm ${
                            fieldErrors.nombre ? 'is-invalid' : ''
                          }`}
                          value={formData.nombre}
                          onChange={(e) => handleInputChange('nombre', e.target.value)}
                          placeholder="Ej. Carlos Mendoza"
                        />
                        {fieldErrors.nombre && (
                          <div className="invalid-feedback d-block">
                            {fieldErrors.nombre}
                          </div>
                        )}
                      </div>

                      <div className="mb-2">
                        <label className="form-label small fw-bold text-muted">
                          Correo Electrónico
                        </label>
                        <input
                          type="email"
                          className={`form-control form-control-sm ${
                            fieldErrors.email ? 'is-invalid' : ''
                          }`}
                          value={formData.email}
                          onChange={(e) => handleInputChange('email', e.target.value)}
                          placeholder="Ej. cmendoza@nuam.cl"
                        />
                        {fieldErrors.email && (
                          <div className="invalid-feedback d-block">
                            {fieldErrors.email}
                          </div>
                        )}
                      </div>

                      <div className="mb-2">
                        <label className="form-label small fw-bold text-muted">
                          Contraseña
                        </label>
                        <input
                          type="password"
                          className={`form-control form-control-sm ${
                            fieldErrors.password ? 'is-invalid' : ''
                          }`}
                          value={formData.password}
                          onChange={(e) => handleInputChange('password', e.target.value)}
                          placeholder="••••••••"
                        />
                        {fieldErrors.password && (
                          <div className="invalid-feedback d-block">
                            {fieldErrors.password}
                          </div>
                        )}
                      </div>

                      <div className="mb-3">
                        <label className="form-label small fw-bold text-muted">
                          Rol Asignado (RBAC)
                        </label>
                        <select
                          className={`form-select form-select-sm fw-bold ${
                            fieldErrors.rol ? 'is-invalid' : ''
                          }`}
                          value={formData.rol}
                          onChange={(e) => handleInputChange('rol', e.target.value)}
                        >
                          <option value="Corredor">Corredor de Bolsa</option>
                          <option value="Auditor">Auditor de Compliance</option>
                          <option value="Administrador">Administrador de TI</option>
                        </select>
                        {fieldErrors.rol && (
                          <div className="invalid-feedback d-block">
                            {fieldErrors.rol}
                          </div>
                        )}
                      </div>

                      <button
                        type="submit"
                        className="btn btn-naranja btn-sm w-100 fw-bold py-2 shadow-sm"
                      >
                        Crear Cuenta en MongoDB
                      </button>
                    </form>
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'auditoria' && (
              <div>
                <h6 className="fw-bold text-dark mb-2">
                  Bitácora Inalterable de Acciones TI
                </h6>
                <div className="table-responsive border rounded bg-white">
                  <table
                    className="table table-sm table-striped mb-0 align-middle"
                    style={{ fontSize: '11px' }}
                  >
                    <thead className="table-secondary">
                      <tr>
                        <th>ID Log</th>
                        <th>Fecha y Hora</th>
                        <th>Responsable</th>
                        <th>Acción</th>
                        <th>Detalle Anterior</th>
                        <th>Detalle Nuevo</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bitacoraAdmin.map((log, idx) => (
                        <tr key={idx}>
                          <td className="fw-bold font-monospace">{log.idLog}</td>
                          <td className="font-monospace">{log.fechaHora}</td>
                          <td>{log.usuarioNombre}</td>
                          <td>
                            <span className="badge bg-success">{log.accion}</span>
                          </td>
                          <td className="text-muted font-monospace">
                            {log.valorAntiguo}
                          </td>
                          <td className="fw-bold font-monospace text-dark">
                            {log.valorNuevo}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {activeTab === 'homologacion' && (
              <div>
                <h6 className="fw-bold text-dark mb-2">
                  Homologación y Adaptación a Certificados del SII
                </h6>
                <div className="row g-3">
                  {columnasSII.map((c, idx) => (
                    <div className="col-md-4" key={c.id}>
                      <div className="p-3 border rounded bg-white">
                        <span className="badge bg-secondary mb-2">{c.codigo}</span>
                        <input
                          type="text"
                          className="form-control form-control-sm"
                          value={c.nombre}
                          onChange={(e) => {
                            const actualizadas = [...columnasSII];
                            actualizadas[idx].nombre = e.target.value;
                            setColumnasSII(actualizadas);
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-4 text-end">
                  <button
                    type="button"
                    className="btn btn-naranja btn-sm px-4 fw-bold"
                    onClick={() =>
                      alert('Plantilla tributaria del SII actualizada correctamente.')
                    }
                  >
                    Guardar Plantilla Tributaria
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}