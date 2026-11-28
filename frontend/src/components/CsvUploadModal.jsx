import React, { useState } from 'react';
import { createCalificacionApi } from '../services/api'; // <--- Importamos tu servicio oficial

export default function CsvUploadModal({ isOpen, onClose, onProcessBulkUpload }) {
  const [file, setFile] = useState(null);
  const [previewData, setPreviewData] = useState([]);
  const [loading, setLoading] = useState(false);

  if (!isOpen) return null;

  // Manejar la lectura del archivo CSV localmente
  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    if (!selectedFile) return;
    setFile(selectedFile);

    const reader = new FileReader();
    reader.onload = (event) => {
      const text = event.target.result;
      parseCsv(text);
    };
    reader.readAsText(selectedFile);
  };

  // Parseador de CSV adaptable a comas (,) o punto y coma (;)
  const parseCsv = (text) => {
    const lines = text.split('\n').filter(line => line.trim() !== '');
    if (lines.length === 0) return;

    const headerLine = lines[0];
    const delimiter = headerLine.includes(';') ? ';' : ',';
    const headers = headerLine.split(delimiter).map(h => h.trim().toLowerCase().replace(/"/g, ''));

    const parsedRows = [];

    for (let i = 1; i < lines.length; i++) {
      const currentLine = lines[i].split(delimiter).map(val => val.trim().replace(/"/g, ''));
      if (currentLine.length < headers.length) continue;

      let rowObj = {};
      headers.forEach((header, index) => {
        rowObj[header] = currentLine[index];
      });

      // Mapeo adaptado exactamente a los campos del Backend
      parsedRows.push({
        ejercicio: parseInt(rowObj['ejercicio'] || rowObj['ano'] || 2026, 10),
        instrumento: (rowObj['instrumento'] || rowObj['codigo'] || 'sin_instrumento').toLowerCase(),
        secuencia_evento: parseInt(rowObj['secuencia_evento'] || rowObj['secuencia'] || 1, 10),
        fecha_pago: rowObj['fecha_pago'] || rowObj['fecha'] || "",
        descripcion: rowObj['descripcion'] || "",
        isfut_isift: rowObj['isfut_isift'] || rowObj['isfut'] || "",
        origen: rowObj['origen'] || "Nacional",
        factor_actualizacion: parseFloat(rowObj['factor_actualizacion'] || rowObj['factor'] || 1.0)
      });
    }

    setPreviewData(parsedRows);
  };

  // Enviar los datos procesados usando tu servicio centralizado
  const handleSubmit = async () => {
    if (previewData.length === 0) {
      alert("No hay datos válidos para procesar en el archivo.");
      return;
    }

    setLoading(true);
    try {
      // 1. Guardar el lote en el backend (soporta listas con many=True)
      await createCalificacionApi(previewData);
    } catch (error) {
      console.error("Error al ingestar el lote:", error);
      alert("Error al conectar con el servidor. Revisa que Django esté encendido.");
      setLoading(false);
      return;
    }

    // 2. El lote ya se guardó correctamente en el backend
    alert("¡Carga masiva procesada e integrada correctamente!");

    try {
      if (typeof onProcessBulkUpload === 'function') {
        await onProcessBulkUpload(previewData);
      }
    } catch (callbackError) {
      console.error("Error al actualizar la vista tras la carga masiva:", callbackError);
    } finally {
      setFile(null);
      setPreviewData([]);
      setLoading(false);
      onClose();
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
              <input type="file" className="form-control" accept=".csv" onChange={handleFileChange} />
            </div>

            {previewData.length > 0 && (
              <div className="alert alert-success">
                Se han leído <strong>{previewData.length}</strong> registros listos para cargar.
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
            <button type="button" className="btn btn-secondary" onClick={onClose}>Cancelar</button>
            <button 
              type="button" 
              className="btn btn-primary" 
              onClick={handleSubmit} 
              disabled={loading || previewData.length === 0}
            >
              {loading ? "Procesando..." : "Confirmar e Ingestar Lote"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}