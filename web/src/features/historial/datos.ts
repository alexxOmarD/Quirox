// El PDF del historial clínico (QRX-024, spec 002 N16). La descarga la hace el navegador con la sesión.
export const urlDelHistorial = (pacienteId: string) => `/api/pacientes/${pacienteId}/historial.pdf`
