/**
 * Cliente de API para el frontend del Data Steward.
 * Consume los endpoints REST de FastAPI interceptados por MSW en desarrollo.
 */

import { AUTH_REAL, tokenActual } from './auth.js'

const API_CONFIGURADA =(import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '')

// En *.vercel.app la página llama a la API en su mismo origen y Vercel la reenvía a la EC2 (frontend/vercel.json).
// Sirve en redes que bloquean el dominio propio (la del Tec lo clasifica como "parked"). En dev.<dominio> y en
// local se usa VITE_API_URL tal cual.
const MISMO_ORIGEN = Boolean(API_CONFIGURADA) && typeof window !== 'undefined'
  && window.location.hostname.endsWith('.vercel.app')

export const API_BASE_URL = MISMO_ORIGEN ? window.location.origin : API_CONFIGURADA

const USUARIO_DEV = import.meta.env.VITE_API_DEV_USUARIO
// Con Cognito (AUTH_REAL) la identidad es el token; sin él, el usuario fijo de desarrollo.
export const CASOS_REALES = Boolean(API_BASE_URL && (AUTH_REAL || USUARIO_DEV))
export const SESION_EXPIRADA = 'dsa-sesion-expirada'

export async function identidadApi() {
  if (AUTH_REAL) {
    const token = await tokenActual()
    return token ? { Authorization: `Bearer ${token}` } : {}
  }
  return USUARIO_DEV ? { 'X-Usuario': USUARIO_DEV, 'X-Rol': 'analista' } : {}
}

/** Con Cognito, un 401 significa que la sesión ya no sirve: la app regresa al inicio de sesión. */
export function revisarSesion(resp) {
  if (AUTH_REAL && resp.status === 401) window.dispatchEvent(new Event(SESION_EXPIRADA))
}

export async function apiFetch(endpoint, opciones = {}) {
  const { headers, ...peticion } = opciones
  const identidad = await identidadApi()
  const resp = await fetch(`${API_BASE_URL}${endpoint}`, {
    headers: {
      'Content-Type': 'application/json',
      ...identidad,
      ...headers,
    },
    ...peticion,
  })
  if (!resp.ok) {
    revisarSesion(resp)
    const error = await resp.json().catch(() => ({ detalle: resp.statusText }))
    throw new Error(error.detalle || (typeof error.detail === 'string' ? error.detail : null) || error.message || `Error ${resp.status}`)
  }
  return resp.json()
}

// --- Endpoints de Casos ---

export async function obtenerCasos(filtros = {}) {
  const params = new URLSearchParams()
  if (filtros.tipo) params.append('tipo', filtros.tipo)
  if (filtros.estado) params.append('estado', filtros.estado)
  const qs = params.toString() ? `?${params.toString()}` : ''
  return apiFetch(`/api/casos${qs}`)
}

export async function obtenerDetalleCaso(casoId) {
  return apiFetch(`/api/casos/${casoId}`)
}

export async function crearCaso(datos) {
  return apiFetch('/api/casos', {
    method: 'POST',
    body: JSON.stringify(datos),
  })
}

export async function obtenerUrlSubida(nombreArchivo, tipoDocumento, tamanoBytes) {
  return apiFetch('/api/casos/url-subida', {
    method: 'POST',
    body: JSON.stringify({ nombre_archivo: nombreArchivo, tipo_documento: tipoDocumento, tamano_bytes: tamanoBytes }),
  })
}

export async function registrarDecisionCaso(casoId, decision) {
  return apiFetch(`/api/casos/${casoId}/decision`, {
    method: 'POST',
    body: JSON.stringify(decision),
  })
}

// --- Endpoints de Bitácora ---

export async function obtenerBitacora(filtros = {}) {
  const params = new URLSearchParams()
  if (filtros.caso) params.append('caso', filtros.caso)
  if (filtros.quien) params.append('quien', filtros.quien)
  if (filtros.accion) params.append('accion', filtros.accion)
  const qs = params.toString() ? `?${params.toString()}` : ''
  return apiFetch(`/api/bitacora${qs}`)
}

export async function subirFactura(archivo) {
  const { upload_url, s3_key, content_type } = await obtenerUrlSubida(archivo.name, 'Factura', archivo.size)
  const respuesta = await fetch(upload_url, {
    method: 'PUT',
    headers: { 'Content-Type': content_type, 'If-None-Match': '*' },
    body: archivo,
  })
  if (!respuesta.ok) throw new Error(`Falló la subida del archivo (${respuesta.status}).`)
  return crearCaso({ archivo: archivo.name, tipo: 'Factura', s3_key })
}

// --- Accesos (Cognito) ---

/** Estado de acceso de quien inició sesión: sin_solicitud, pendiente, aprobada o rechazada. */
export async function obtenerMiAcceso() {
  return apiFetch('/api/me')
}

export async function solicitarAcceso(area, nombre) {
  return apiFetch('/api/solicitudes', {
    method: 'POST',
    body: JSON.stringify({ area, ...(nombre ? { nombre } : {}) }),
  })
}

export async function listarSolicitudes(estado = 'pendiente') {
  return apiFetch(`/api/admin/solicitudes?estado=${encodeURIComponent(estado)}`)
}

export async function listarEntidades() {
  return apiFetch('/api/admin/entidades')
}

export async function aprobarSolicitud(usuarioId, { rol, entidades }) {
  return apiFetch(`/api/admin/solicitudes/${encodeURIComponent(usuarioId)}/aprobar`, {
    method: 'POST',
    body: JSON.stringify({ rol, entidades }),
  })
}

export async function rechazarSolicitud(usuarioId, motivo) {
  return apiFetch(`/api/admin/solicitudes/${encodeURIComponent(usuarioId)}/rechazar`, {
    method: 'POST',
    body: JSON.stringify({ motivo }),
  })
}
