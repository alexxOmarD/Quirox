// Equivalentes de app/schemas/. Cambian juntos. Dinero: enteros en centavos.
export type Id = string;
/** ISO 8601 con zona. */
export type Instante = string;
/** AAAA-MM-DD */
export type Fecha = string;
/** Decimal exacto serializado como texto. */
export type Decimal = string;

export type Rol = "medico" | "asistente";
export type Pagador = "paciente" | "aseguradora";
export type FormaPago = "efectivo" | "tarjeta" | "transferencia" | "cheque";
export type EstadoSolicitud = "nueva" | "convertida" | "descartada";
export type EstadoCita = "por_confirmar" | "confirmada" | "atendida" | "cancelada";
export type EstadoCaso = "programado" | "realizado" | "cancelado";
export type Modalidad = "pago_directo" | "programacion" | "reembolso";
export type EstadoTramite =
  | "borrador" | "documentos_pendientes" | "enviado" | "en_revision"
  | "autorizado" | "rechazado" | "pagado" | "cerrado";
export type Componente = "aseguradora" | "deducible" | "coaseguro" | "no_cubierto";
export type TipoDocumento =
  | "poliza" | "constancia_fiscal" | "identificacion" | "estudio" | "consentimiento" | "otro";
export type EstadoDocumento = "por revisar" | "confirmado" | "rechazado";

export interface ConsultorioLeer { id: Id; nombre: string; slug: string; ia_habilitada: boolean }
export interface UsuarioLeer {
  id: Id; nombre: string; correo: string; rol: Rol; activo: boolean;
  cedula: string | null; institucion_titulo: string | null;
}
export interface LigaCrear { paciente_id: Id }
export interface LigaLeer {
  id: Id; paciente_id: Id; creada_por: Id; creado_en: Instante; expira_en: Instante;
  revocada_en: Instante | null; archivos_recibidos: number;
}
/** Solo al crearla: la liga completa no se vuelve a mostrar. */
export type LigaCreada = LigaLeer & { url: string };
export interface BitacoraLeer {
  id: Id; usuario_id: Id | null; accion: string; recurso_tipo: string | null;
  recurso_id: Id | null; datos: Record<string, unknown>; creada_en: Instante;
}
export interface SolicitudIALeer {
  id: Id; funcion: "dictado_nota" | "extraccion_documento"; usuario_id: Id;
  recurso_tipo: string; recurso_id: Id; proveedor: string; modelo: string;
  version_instrucciones: string; estado_tecnico: "ok" | "invalida" | "fallo_proveedor";
  transcripcion: string | null; sugerencia: Record<string, unknown> | null;
  resultado: "aceptada" | "editada" | "descartada" | null;
  resultado_por_campo: Record<string, unknown> | null; creada_en: Instante;
  resuelta_en: Instante | null; resuelta_por: Id | null; cerrada_por_solicitud_id: Id | null;
}

export interface SolicitudCrear {
  consultorio: string; nombre: string; telefono: string; motivo: string; tipo: string;
  aseguradora?: string | null; aviso_version: number; finalidades: string[];
}
export interface SolicitudLeer {
  id: Id; folio: string; nombre: string; telefono: string; motivo: string; tipo: string;
  aseguradora: string | null; estado: EstadoSolicitud; paciente_id: Id | null; creada_en: Instante;
}
export interface PacienteCrear {
  nombre: string; nacimiento?: Fecha | null; telefono?: string | null;
  alergias?: string[]; antecedentes?: string | null;
}
export interface PolizaCrear { aseguradora: string; numero: string; vigencia_fin?: Fecha | null }
export type PolizaLeer = Required<PolizaCrear> & { id: Id; paciente_id: Id };
export type PacienteLeer = Required<PacienteCrear> & {
  id: Id; polizas: PolizaLeer[]; perfiles_fiscales: PerfilFiscalLeer[];
};
export interface CitaCrear {
  medico_id: Id; sede_id: Id; paciente_id: Id; solicitud_id?: Id | null;
  inicio: Instante; fin: Instante; tipo: string;
}
export type CitaLeer = Required<CitaCrear> & { id: Id; estado: EstadoCita };
export interface CasoCrear {
  paciente_id: Id; procedimiento: string; hospital?: string | null; fecha: Instante;
  equipo?: string[]; origen: "programada" | "urgencia";
}
export type CasoLeer = Required<CasoCrear> & { id: Id; medico_id: Id; estado: EstadoCaso };
export interface NotaInternaCrear {
  texto: string; menciones?: Id[]; recurso_tipo?: string | null; recurso_id?: Id | null;
}
export type NotaInternaLeer = Required<NotaInternaCrear> & {
  id: Id; autor_id: Id; creada_en: Instante;
};
export interface PendienteLeer {
  id: Id; asignado_a: Id | null; paciente_id: Id | null; caso_id: Id | null;
  texto: string; origen: string; estado: "abierto" | "hecho" | "cancelado";
}

export interface SignosVitales {
  ta_sistolica?: number | null; ta_diastolica?: number | null; fc?: number | null;
  fr?: number | null; temperatura?: Decimal | null; spo2?: number | null;
  peso_kg?: Decimal | null; talla_cm?: Decimal | null;
}
export interface ConsultaCrear {
  paciente_id: Id; cita_id?: Id | null; signos_vitales?: SignosVitales;
  observaciones?: string | null; exploracion?: string | null;
  diagnosticos?: string[]; plan?: string | null;
}
export interface AdendaCrear { texto: string }
export interface AdendaLeer {
  id: Id; consulta_id: Id; autor_id: Id; texto: string; creada_en: Instante;
}
export type ConsultaLeer = Required<ConsultaCrear> & {
  id: Id; medico_id: Id; estado: "borrador" | "firmada" | "descartada"; version: number;
  imc: Decimal | null; firmada_en: Instante | null; adendas: AdendaLeer[];
};
export interface Medicamento {
  generico: string; presentacion: string; dosis: string; via: string;
  frecuencia: string; duracion: string;
}
export interface RecetaCrear { consulta_id: Id; medicamentos: Medicamento[] }
export interface RecetaLeer {
  id: Id; folio: string; consulta_id: Id; estado: "emitida" | "cancelada";
  emitida_en: Instante; medicamentos: Medicamento[];
}
export interface DocumentoLeer {
  id: Id; paciente_id: Id; tipo: TipoDocumento; direccion: "enviado" | "recibido";
  estado: EstadoDocumento; canal: "liga" | "consultorio"; creado_en: Instante;
}
export interface AvisoLeer {
  version: number; texto: string; finalidades: Record<string, unknown>[];
}

export interface LineaCrear {
  concepto: string; descripcion_interna?: string | null; cantidad: number;
  precio_centavos: number; responsable: Pagador;
}
export type LineaLeer = Required<LineaCrear> & {
  id: Id; componente: Componente | null; revierte_id: Id | null;
};
export interface CargoCrear {
  paciente_id: Id; origen_tipo: "consulta" | "cirugia"; origen_id: Id; lineas: LineaCrear[];
}
export interface AplicacionLeer {
  id: Id; pago_id: Id; linea_id: Id; monto_centavos: number; revierte_id: Id | null;
}
export interface SaldoResponsable {
  responsable: Pagador; total_centavos: number; saldo_centavos: number;
}
export interface CargoLeer {
  id: Id; paciente_id: Id; origen_tipo: "consulta" | "cirugia"; origen_id: Id;
  lineas: LineaLeer[]; aplicaciones: AplicacionLeer[];
  total_centavos: number; saldo_centavos: number; por_responsable: SaldoResponsable[];
}
export interface AplicacionCrear { linea_id: Id; monto_centavos: number }
export interface PagoCrear {
  paciente_id: Id; pagador: Pagador; forma: FormaPago; monto_centavos: number;
  referencia?: string | null; comprobante_documento_id?: Id | null;
  aplicaciones?: AplicacionCrear[] | null;
}
export interface PagoLeer {
  id: Id; paciente_id: Id; pagador: Pagador; forma: FormaPago; monto_centavos: number;
  referencia: string | null; comprobante_documento_id: Id | null; fecha_caja: Fecha; recibido_en: Instante; recibido_por: Id;
  revierte_id: Id | null;
}
export interface CajaAbrir { fondo_centavos: number }
export interface CorteCrear {
  fecha: Fecha; contado: { forma: FormaPago; contado_centavos: number }[]; nota?: string | null;
}
/** El día de caja, abierto o cerrado. */
export interface CorteLeer {
  fecha: Fecha; fondo_centavos: number;
  formas: {
    forma: FormaPago; esperado_centavos: number; contado_centavos: number | null;
    diferencia_centavos: number | null;
  }[];
  movimientos: PagoLeer[];
  cerrado_por: Id | null; cerrado_en: Instante | null; nota: string | null;
}
export interface TramiteCrear {
  paciente_id: Id; caso_id: Id; aseguradora: string; modalidad: Modalidad;
}
export interface TramiteHistorialLeer {
  id: Id; de: EstadoTramite | null; a: EstadoTramite; por: Id; en: Instante;
  nota: string | null; datos: Record<string, unknown>;
}
export type TramiteLeer = TramiteCrear & {
  id: Id; estado: EstadoTramite; folio: string | null; cargo_id: Id | null;
  autorizado_centavos: number | null; deducible_centavos: number | null;
  coaseguro_centavos: number | null; aseguradora_paga_centavos: number | null;
  paciente_paga_centavos: number | null; version: number;
  historial: TramiteHistorialLeer[];
};
export interface PerfilFiscalCrear {
  paciente_id: Id; rfc: string; razon_social: string; cp: string; regimen: string;
  uso_cfdi: string; constancia_fecha?: Fecha | null; documento_id?: Id | null;
}
export type PerfilFiscalLeer = Required<PerfilFiscalCrear> & { id: Id };
export interface FacturaLeer {
  id: Id; paciente_id: Id; cargo_id: Id | null; uuid_fiscal: Id; total_centavos: number;
  forma_pago: string; rfc_receptor: string; xml_archivo_id: Id; pdf_archivo_id: Id | null;
}

type Base = { evento_id: Id };
export type Evento = Base &
  (
    | { tipo: "solicitud.creada"; solicitud_id: Id }
    | { tipo: "cita.creada"; cita_id: Id; paciente_id: Id }
    | { tipo: "cirugia.registrada"; caso_id: Id; paciente_id: Id }
    | { tipo: "pendiente.creado"; pendiente_id: Id }
    | { tipo: "documento.recibido"; documento_id: Id; paciente_id: Id }
    | { tipo: "pago.registrado"; pago_id: Id; paciente_id: Id; es_reverso: boolean }
  );
