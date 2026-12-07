export type Rol = "ROOT" | "ADMINISTRADOR" | "CLIENTE";

export interface Perfil {
  documento: string;
  tipo_documento: "CEDULA" | "PASAPORTE";
  nombres: string;
  apellidos: string;
  fecha_nacimiento: string;
  lugar_nacimiento: string;
  direccion_facturacion: string;
  genero: "FEMENINO" | "MASCULINO" | "OTRO";
  correo: string;
  imagen_url: string | null;
}

export interface UsuarioDetalle {
  id: string;
  nombre_usuario: string;
  rol: Rol;
  perfil: Perfil | null;
  perfil_completo: boolean;
}

export interface Administrador {
  id: string;
  nombre_usuario: string;
  rol: Rol;
  fecha_creacion: string;
  activo: boolean;
}

export interface Ciudad {
  codigo: string;
  nombre: string;
  pais: string;
  zona_horaria: string;
  es_capital_nacional: boolean;
  origen_internacional: boolean;
  destino_internacional: boolean;
}

export interface CiudadCorta {
  codigo: string;
  nombre: string;
  pais: string;
}

export interface Vuelo {
  codigo: string;
  tipo: "NACIONAL" | "INTERNACIONAL";
  origen: CiudadCorta;
  destino: CiudadCorta;
  salida_local: string;
  salida_utc: string;
  duracion_min: number;
  llegada_local: string;
  estado: "PROGRAMADO" | "CANCELADO" | "REALIZADO";
  imagen_url: string;
  tarifas: { primera: string; economica: string };
  precios?: { primera: string; economica: string } | null;
  disponibles: { primera: number; economica: number };
  editable: boolean;
  cancelacion?: CancelacionVuelo | null;
}

export interface CancelacionVuelo {
  tipo: "ORDINARIA" | "FUERZA_MAYOR" | "SIN_VENTAS";
  causal: string | null;
  fecha: string;
  observacion: string | null;
  afectadas: number;
  pendientes: number;
}

export interface ResultadoBusqueda {
  total: number;
  vuelos: Vuelo[];
}

export interface Noticia {
  id: string;
  tipo: "NUEVO_VUELO" | "PROMOCION";
  titulo: string;
  imagen_url: string;
  precio_unitario: string;
  fecha_publicacion: string;
  vuelo_codigo: string;
  origen: CiudadCorta;
  destino: CiudadCorta;
  salida_local: string;
  llegada_local: string;
}

export interface Actividad {
  tipo: string;
  fecha: string;
  origen: string | null;
  destino: string | null;
  fecha_desde: string | null;
  fecha_hasta: string | null;
  precio_min: string | null;
  precio_max: string | null;
  pasajeros: number | null;
}

/** Estado que devuelven las acciones de los formularios. */
export interface EstadoFormulario {
  ok?: boolean;
  mensaje?: string;
  campos?: Record<string, string>;
  valores?: Record<string, string>;
}

export type Clase = "PRIMERA" | "ECONOMICA";
export type EstadoReserva = "RESERVADA" | "PAGADA" | "CANCELADA" | "VENCIDA" | "REPROGRAMADA";

export interface Tramo {
  vuelo_codigo: string;
  tipo_vuelo: "NACIONAL" | "INTERNACIONAL";
  origen: CiudadCorta;
  destino: CiudadCorta;
  salida_local: string;
  llegada_local: string;
  duracion_min: number;
  clase: Clase;
  viajeros: number;
  precio_unitario: string;
  subtotal: string;
}

export interface ReservaResumen {
  codigo: string;
  estado: EstadoReserva;
  tipo_trayecto: "SENCILLO" | "IDA_Y_VUELTA";
  clase: Clase;
  tramos: Tramo[];
  viajeros: number;
  total: string;
  fecha_creacion: string;
  fecha_expiracion: string | null;
  en_carrito: boolean;
  puede_pagar: boolean;
  puede_cancelar: boolean;
  limite_cancelacion: string | null;
  decision_pendiente: boolean;
}

export interface Tiquete {
  id: string;
  vuelo_codigo: string;
  origen: CiudadCorta;
  destino: CiudadCorta;
  tipo_vuelo: string;
  salida_local: string;
  llegada_local: string;
  pasajero_documento: string;
  pasajero_nombre: string;
  silla: number;
  fila: number;
  columna: string;
  posicion: "VENTANA" | "CENTRO" | "PASILLO";
  clase: Clase;
  precio: string;
  estado: string;
  checkin: "PENDIENTE" | "REALIZADO";
  pasajero_registrado: boolean;
  cambio_silla_usado: boolean;
  puede_cambiar_silla: boolean;
  puede_checkin: boolean;
}

export interface ReservaDetalle extends ReservaResumen {
  tiquetes: Tiquete[];
  pago_fecha: string | null;
  reembolso: string | null;
  reembolso_fecha: string | null;
  reembolso_motivo: string | null;
  afectacion: Afectacion | null;
  reprogramada_desde: string | null;
}

export interface Afectacion {
  vuelo_codigo: string;
  tipo: string;
  causal: string | null;
  fecha_cancelacion: string;
  decision: "PENDIENTE" | "REEMBOLSO" | "REPROGRAMACION";
  limite_decision: string;
  reserva_nueva: string | null;
}

export interface Carrito {
  reservas: ReservaResumen[];
  total: string;
  saldo: string;
}

export interface Pago {
  id: string;
  monto_total: string;
  fecha: string;
  reservas: string[];
  saldo: string;
}

export interface TarjetaGuardada {
  id: string;
  tipo: "CREDITO" | "DEBITO";
  franquicia: string;
  titular: string;
  ultimos_digitos: string;
  vencimiento: string;
}

export interface Movimiento {
  id: string;
  tipo: "AJUSTE_MANUAL" | "DEBITO_COMPRA" | "ABONO_REEMBOLSO";
  monto: string;
  fecha: string;
  saldo_resultante: string;
  descripcion: string | null;
}

export interface Monedero {
  saldo: string;
  tarjetas: TarjetaGuardada[];
  movimientos: Movimiento[];
}

export interface SillaMapa {
  numero: number;
  fila: number;
  columna: string;
  posicion: "VENTANA" | "CENTRO" | "PASILLO";
  clase: Clase;
  ocupada: boolean;
  propia: boolean;
}

export interface MapaSillas {
  tiquete: Tiquete;
  columnas: string;
  sillas: SillaMapa[];
  motivo_no_disponible: string | null;
}

export interface Promocion {
  id: string;
  vuelo_codigo: string;
  clase: Clase;
  tipo_descuento: "PORCENTAJE" | "VALOR_FIJO";
  valor: string;
  fecha_inicio: string;
  fecha_fin: string;
  activa: boolean;
  descripcion: string;
  precio_promocion: string;
  vigente: boolean;
}

export interface Causal {
  id: number;
  nombre: string;
  descripcion: string | null;
  activa: boolean;
  usos: number;
}

export interface Suscripcion {
  activa: boolean;
  fecha_alta: string | null;
  puede_suscribirse: boolean;
  motivo: string | null;
}

export interface Notificacion {
  id: string;
  titulo: string;
  tipo: string;
  vuelo_codigo: string;
  precio_unitario: string;
  fecha: string;
  leida: boolean;
}

export interface Bandeja {
  sin_leer: number;
  notificaciones: Notificacion[];
}

export interface MensajeHilo {
  id: string;
  texto: string;
  fecha: string;
  autor: string;
  de_administracion: boolean;
  leido: boolean;
}

export interface ConversacionResumen {
  id: string;
  asunto: string;
  cliente: string;
  fecha_inicio: string;
  ultimo_mensaje: string;
  fecha_ultimo: string;
  sin_responder: boolean;
  sin_leer: number;
}

export interface ConversacionDetalle extends ConversacionResumen {
  mensajes: MensajeHilo[];
}

export interface Recomendacion {
  vuelo: Vuelo;
  motivo: string;
  puntaje: number;
}

export interface MensajeChatbot {
  emisor: "USUARIO" | "ASISTENTE";
  texto: string;
  fecha: string;
  acciones: { etiqueta: string; url: string }[];
  vuelos: { codigo: string; origen: string; destino: string; salida_local: string; precio_desde: number; motivo: string | null }[];
}

export interface Chatbot {
  contexto: "VISITANTE" | "CLIENTE";
  mensajes: MensajeChatbot[];
}
