import React, { useState } from 'react';
import { createCalificacionApi } from '../services/api';

function splitCsvLine(line, delimiter) {
  const result = [];
  let current = '';
  let inQuotes = false;

  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === delimiter && !inQuotes) {
      result.push(current.trim());
      current = '';
    } else {
      current += ch;
    }
  }
  result.push(current.trim());
  return result;
}

function parseFactoresCell(rawFactores) {
  if (!rawFactores) return {};
  try {
    const parsed = JSON.parse(rawFactores);
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    // Si el JSON está malformado, devolvemos un marcador para que el backend o la vista lo detecten
    return { __raw_invalid__: rawFactores };
  }
}

export default function CsvUploadModal({ isOpen, onClose, onProcessBulkUpload }) {
  const [file, setFile] = useState(null);
  const [previewData, setPreviewData] = useState([]);
  const [loading, setLoading] = useState(false);
  const [resultadoCarga, setResultadoCarga] = useState(null);

  if (!isOpen) return null;

  const handleFileChange = (e) => {
    const selectedFile = e.target.files?.[0];
    if (!selectedFile) return;
    setFile(selectedFile);
    setResultadoCarga(null);

    const reader = new FileReader();
    reader.onload = (event) => {
      const text = event.target?.result || '';
      parseCsv(text);
    };
    reader.readAsText(selectedFile, 'utf-8');
  };

  const parseCsv = (text) => {
    const lines = text
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line !== '');
    if (lines.length === 0) return;

    const headerLine = lines[0];
    const delimiter = headerLine.includes(';') ? ';' : ',';
    const headers = splitCsvLine(headerLine, delimiter).map((h) =>
      h.toLowerCase().replace(/^"|"$/g, '')
    );

    const parsedRows = [];

    for (let i = 1; i < lines.length; i += 1) {
      const values = splitCsvLine(lines[i], delimiter);
      const rowObj = {};
      headers.forEach((header, idx) => {
        rowObj[header] = values[idx] ?? '';
      });

      const ejercicioRaw = rowObj.ejercicio ?? rowObj.ano ?? '';
      const secuenciaRaw = rowObj.secuencia_evento ?? rowObj.secuencia ?? '';
      const factorRaw = rowObj.factor_actualizacion ?? rowObj.factor ?? '1.0';

      parsedRows.push({
        ejercicio: ejercicioRaw === '' ? null : Number(ejercicioRaw),
        instrumento: String(rowObj.instrumento || rowObj.codigo || '').trim().toLowerCase(),
        secuencia_evento: secuenciaRaw === '' ? null : Number(secuenciaRaw),
        fecha_pago: rowObj.fecha_pago || rowObj.fecha || '',
        descripcion: rowObj.descripcion || '',
        isfut_isift: rowObj.isfut_isift || rowObj.isfut || '',
        origen: rowObj.origen || 'Nacional',
        factor_actualizacion: factorRaw === '' ? 1.0 : Number(factorRaw),
        fuente_ingreso: rowObj.fuente_ingreso || 'Carga Masiva CSV',
        ultima_modificacion: rowObj.ultima_modificacion || 'Original',
        factores: parseFactoresCell(rowObj.factores),
      });
    }

    setPreviewData(parsedRows);
  };

  const handleSubmit = async () => {
    if (previewData.length === 0) {
      alert('No hay datos válidos para procesar en el archivo.');
      return;
    }

    setLoading(true);
    setResultadoCarga(null);

    try {
      const respuesta = await createCalificacionApi(previewData);
      const rechazadosCount = respuesta?.rechazados_count ?? 0;
      const guardadosCount = respuesta?.guardados_count ?? previewData.length;

      setResultadoCarga(respuesta);

      if (typeof onProcessBulkUpload === 'function') {
        await onProcessBulkUpload(previewData);
      }

      if (rechazadosCount > 0) {
        alert(
          `Carga parcial (HTTP 207): ${guardadosCount} guardados y ${rechazadosCount} rechazados. Revisa el detalle en el modal.`
        );
      } else {
        alert('¡Carga masiva procesada e integrada correctamente!');
        setFile(null);
        setPreviewData([]);
        onClose();
      }
    } catch (error) {
      console.error('Error al ingestar el lote:', error);
      const data = error?.data;
      if (data && typeof data === 'object') {
        setResultadoCarga(data);
        alert(data.error || data.mensaje || 'El lote fue rechazado por validaciones del servidor.');
      } else {
        alert('Error al conectar con el servidor. Revisa que Django esté encendido.');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal show d-block" style={{ backgroundColor: 'rgba(0,0,0,0.5)' }}>
      <div className="modal-dialog modal-lg">
        <div className="modal-content">
          <div className="modal-header">
            <h5 className="modal-title">Carga Masiva de Calificaciones Tributarias (CSV)</h5>
            <button type="button" className="btn-close" onClick={onClose}></button>
          </div>

          <div className="modal-body">
            <div className="mb-3">
              <label className="form-label fw-bold">Selecciona tu archivo CSV:</label>
              <input
                type="file"
                className="form-control"
                accept=".csv"
                onChange={handleFileChange}
              />
            </div>

            {previewData.length > 0 && (
              <div className="alert alert-success">
                Se han leído <strong>{previewData.length}</strong> registros listos para cargar.
              </div>
            )}

            {resultadoCarga?.rechazados?.length > 0 && (
              <div className="alert alert-warning small">
                <strong>Registros rechazados ({resultadoCarga.rechazados_count}):</strong>
                <ul className="mb-0 mt-1">
                  {resultadoCarga.rechazados.map((item, idx) => (
                    <li key={idx}>
                      Fila {item.fila}: {JSON.stringify(item.errores)}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {previewData.length > 0 && (
              <div className="table-responsive" style={{ maxHeight: '250px', overflowY: 'auto' }}>
                <table className="table table-sm table-bordered">
                  <thead className="table-light">
                    <tr>
                      <th>Ejercicio</th>
                      <th>Instrumento</th>
                      <th>Secuencia</th>
                      <th>Fecha Pago</th>
                      <th>Factor</th>
                    </tr>
                  </thead>
                  <tbody>
                    {previewData.slice(0, 5).map((row, idx) => (
                      <tr key={idx}>
                        <td>{row.ejercicio}</td>
                        <td>{row.instrumento}</td>
                        <td>{row.secuencia_evento}</td>
                        <td>{row.fecha_pago}</td>
                        <td>{row.factor_actualizacion}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="modal-footer">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancelar
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleSubmit}
              disabled={loading || previewData.length === 0}
            >
              {loading ? 'Procesando...' : 'Confirmar e Ingestar Lote'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}