/**
 * Autenticación con Amazon Cognito (Amplify v6).
 *
 * Se activa solo si el build trae VITE_COGNITO_USER_POOL_ID y VITE_COGNITO_CLIENT_ID. Sin ellas el frontend sigue
 * como hasta ahora (usuario fijo de desarrollo con VITE_API_DEV_USUARIO), así que el cambio no rompe dev ni local.
 *
 * El backend valida el token de identidad (id token): de ahí salen el usuario (sub), el correo, el nombre y el rol
 * (grupo de Cognito). El frontend nunca decide permisos; solo muestra lo que /api/me le devuelve.
 */
import { Amplify } from 'aws-amplify'
import {
  confirmResetPassword, confirmSignIn, confirmSignUp, fetchAuthSession, resendSignUpCode,
  resetPassword, signIn, signOut, signUp,
} from 'aws-amplify/auth'

const POOL = import.meta.env.VITE_COGNITO_USER_POOL_ID
const CLIENTE = import.meta.env.VITE_COGNITO_CLIENT_ID

export const AUTH_REAL = Boolean(POOL && CLIENTE)
export const NOMBRE_APP = 'Data Steward'

// Misma política que el user pool (infra/terraform/modules/cognito).
export const REGLAS_CLAVE = 'Mínimo 8 caracteres, con mayúscula, minúscula y número.'
export const claveValida = (clave) => clave.length >= 8 && /[a-z]/.test(clave) && /[A-Z]/.test(clave) && /\d/.test(clave)

if (AUTH_REAL) {
  Amplify.configure({
    Auth: {
      Cognito: {
        userPoolId: POOL,
        userPoolClientId: CLIENTE,
        loginWith: { email: true },
        signUpVerificationMethod: 'code',
        userAttributes: { email: { required: true }, name: { required: true } },
      },
    },
  })
}

/** Token de identidad vigente (Amplify lo renueva solo). forzar=true pide uno nuevo, por ejemplo tras una aprobación,
 *  para que traiga el grupo recién asignado. */
export async function tokenActual(forzar = false) {
  if (!AUTH_REAL) return null
  try {
    const sesion = await fetchAuthSession({ forceRefresh: forzar })
    return sesion.tokens?.idToken?.toString() ?? null
  } catch {
    return null
  }
}

export const correoNormal = (correo) => correo.trim().toLowerCase()

export async function registrar({ nombre, correo, clave }) {
  return signUp({ username: correoNormal(correo), password: clave, options: { userAttributes: { email: correoNormal(correo), name: nombre.trim() } } })
}

export const confirmarRegistro = (correo, codigo) => confirmSignUp({ username: correoNormal(correo), confirmationCode: codigo.trim() })
export const reenviarCodigo = (correo) => resendSignUpCode({ username: correoNormal(correo) })
export const iniciarSesion = (correo, clave) => signIn({ username: correoNormal(correo), password: clave })
export const responderReto = (respuesta) => confirmSignIn({ challengeResponse: respuesta.trim() })
export const olvideClave = (correo) => resetPassword({ username: correoNormal(correo) })
export const restablecerClave = (correo, codigo, clave) =>
  confirmResetPassword({ username: correoNormal(correo), confirmationCode: codigo.trim(), newPassword: clave })

export async function cerrarSesion() {
  if (!AUTH_REAL) return
  try { await signOut() } catch { /* La sesión local se borra de todos modos. */ }
}

/** Traduce los errores de Cognito a mensajes para la persona. */
export function mensajeError(error) {
  const nombre = error?.name || ''
  const mapa = {
    NotAuthorizedException: 'Correo o contraseña incorrectos.',
    UserNotFoundException: 'Correo o contraseña incorrectos.',
    UsernameExistsException: 'Ya existe una cuenta con ese correo. Inicia sesión.',
    CodeMismatchException: 'El código no es correcto.',
    ExpiredCodeException: 'El código venció. Pide uno nuevo.',
    InvalidPasswordException: `La contraseña no cumple las reglas. ${REGLAS_CLAVE}`,
    LimitExceededException: 'Demasiados intentos. Espera unos minutos.',
    TooManyRequestsException: 'Demasiados intentos. Espera unos minutos.',
    UserNotConfirmedException: 'Falta verificar tu correo.',
    EnableSoftwareTokenMFAException: 'El código de la app autenticadora no es correcto.',
  }
  if (nombre === 'NotAuthorizedException' && /disabled/i.test(error?.message || '')) {
    return 'Tu cuenta está deshabilitada. Contacta al administrador.'
  }
  if (mapa[nombre]) return mapa[nombre]
  // Errores de nuestra API (apiFetch) ya traen un mensaje en español del backend.
  if (nombre === 'Error' && error.message) return error.message
  return 'No se pudo completar la operación. Inténtalo de nuevo.'
}
