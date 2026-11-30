import React, { useState, useEffect, useMemo } from 'react';
import { getAuditoriaApi } from '../services/api'; // ajusta la ruta relativa según tu carpeta

export default function AuditLogPanel() {
    const [logs, setLogs] = useState([]);
    const [loading, setLoading] = useState(true);
    const [filterText, setFilterText] = useState('');
    const [errorMsg, setErrorMsg] = useState('');

    const fetchAuditLogs = async () => {
    setLoading(true);
    setErrorMsg('');
    try {
        const data = await getAuditoriaApi();
        const list = Array.isArray(data) ? data : (data.results || data.logs || []);
        setLogs(list);
    } catch (err) {
        console.error('Error al obtener bitácora de auditoría:', err);
        setErrorMsg(err.message || 'Error al cargar los movimientos de auditoría.');
        setLogs([]);
    } finally {
        setLoading(false);
    }
    };
    useEffect(() => {
    fetchAuditLogs();
    }, []);

    const filteredLogs = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return logs;

    return logs.filter((item) => {
        const combined = [
        item.fecha ?? item.timestamp ?? item.created_at,
        item.usuario ?? item.user ?? item.actor,
        item.rol ?? item.role,
        item.accion ?? item.action ?? item.tipo,
        item.detalle ?? item.descripcion ?? item.message
    ]
        .filter((v) => v !== undefined && v !== null)
        .join(' ')
        .toLowerCase();

    return combined.includes(q);
    });
}, [logs, filterText]);

    return (
    <div className="card border-0 shadow-sm">
        <div className="card-body">
        <div className="d-flex flex-wrap justify-content-between align-items-center gap-3 mb-3">
            <div>
            <h2 className="h5 mb-0 fw-bold text-dark">Bitácora de Últimos Movimientos y Modificaciones</h2>
            <small className="text-muted">
                Trazabilidad de operaciones registradas en el sistema (Solo Lectura)
            </small>
            </div>

            <div className="d-flex align-items-center gap-2">
            <input
                type="search"
                className="form-control form-control-sm"
                style={{ minWidth: '240px' }}
                placeholder="Filtrar por usuario, acción o detalle..."
                value={filterText}
                onChange={(e) => setFilterText(e.target.value)}
            />
            <button
                type="button"
                className="btn btn-outline-dark btn-sm"
                onClick={fetchAuditLogs}
            >
                Actualizar
            </button>
            </div>
        </div>

        {errorMsg && (
        <div className="alert alert-secondary small py-2 mb-3">
            {errorMsg}
        </div>
        )}

        {loading ? (
            <div className="text-center py-4 text-muted small">Cargando bitácora...</div>
        ) : filteredLogs.length === 0 ? (
            <div className="text-center py-4 text-muted small">
            No hay movimientos registrados para mostrar en este momento.
            </div>
        ) : (
            <div className="table-responsive">
            <table className="table table-hover align-middle mb-0 small">
                <thead className="table-dark">
                <tr>
                    <th>FECHA / HORA</th>
                    <th>USUARIO</th>
                    <th>ROL</th>
                    <th>ACCIÓN</th>
                    <th>DETALLE</th>
                </tr>
                </thead>
                <tbody>
                {filteredLogs.map((log, idx) => (
                    <tr key={log.id ?? log._id ?? idx}>
                    <td className="text-nowrap">{log.fecha ?? log.timestamp ?? log.created_at ?? '-'}</td>
                    <td className="fw-semibold">{log.usuario ?? log.user ?? log.actor ?? '-'}</td>
                    <td>
                        <span className="badge bg-secondary">{log.rol ?? log.role ?? '-'}</span>
                    </td>
                    <td>
                        <span className="badge bg-warning text-dark">
                        {log.accion ?? log.action ?? log.tipo ?? '-'}
                        </span>
                    </td>
                    <td>{log.detalle ?? log.descripcion ?? log.message ?? JSON.stringify(log)}</td>
                    </tr>
                ))}
                </tbody>
            </table>
            </div>
        )}
        </div>
    </div>
);
}