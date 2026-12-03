import { useCallback, useEffect, useRef, useState } from 'react'
import { Clock, KeyRound, LogIn, MailCheck, ShieldCheck, Smartphone, UserPlus, XCircle } from 'lucide-react'
import QRCode from 'qrcode'
import { Logo, Banner } from '../components.jsx'
import {
  NOMBRE_APP, REGLAS_CLAVE, cerrarSesion, claveValida, confirmarRegistro, iniciarSesion, mensajeError, olvideClave,
  reenviarCodigo, registrar, responderReto, restablecerClave, tokenActual,
} from '../auth.js'
import { obtenerMiAcceso, solicitarAcceso } from '../api.js'
import './Accesos.css'

const REVISAR_CADA_MS = 15000

/**
 * Inicio de sesión con Cognito y estado de la solicitud de acceso.
 *
 * Pasos: ingresar | registro | codigo | nueva-clave | totp-alta | totp | olvide | restablecer | solicitud | estado.
 * Cuando /api/me dice "aprobada", llama a onListo(acceso) y la app muestra la interfaz.
 */
export default function Acceso({ expirada, onListo }) {
  const [paso, setPaso] = useState('cargando')
  const [correo, setCorreo] = useState('')
  const [clave, setClave] = useState('')
  const [nombre, setNombre] = useState('')
  const [codigo, setCodigo] = useState('')
  const [area, setArea] = useState('')
  const [totp, setTotp] = useState(null) // { qr, secreto }
  const [acceso, setAcceso] = useState(null)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const claveRegistro = useRef('')

  const cargarAcceso = useCallback(async (forzarToken = false) => {
    if (forzarToken) await tokenActual(true) // trae el grupo recién asignado
    const yo = await obtenerMiAcceso()
    setAcceso(yo)
    if (yo.estado === 'aprobada') { onListo(yo); return }
    setNombre((n) => n || yo.nombre || '')
    setPaso(yo.estado === 'sin_solicitud' ? 'solicitud' : 'estado')
  }, [onListo])

  // Al abrir: si ya hay sesión, ir directo al estado de acceso.
  useEffect(() => {
    let vivo = true
    tokenActual().then((token) => {
      if (!vivo) return
      if (!token) { setPaso('ingresar'); return }
      cargarAcceso().catch(() => vivo && setPaso('ingresar'))
    })
    return () => { vivo = false }
  }, [cargarAcceso])

  // Solicitud pendiente: revisa cada 15 s con un token nuevo, para entrar en cuanto el administrador apruebe.
  useEffect(() => {
    if (paso !== 'estado' || acceso?.estado !== 'pendiente') return undefined
    const id = setInterval(() => { cargarAcceso(true).catch(() => {}) }, REVISAR_CADA_MS)
    return () => clearInterval(id)
  }, [paso, acceso, cargarAcceso])

  async function ejecutar(accion) {
    setError(''); setAviso(''); setOcupado(true)
    try { await accion() } catch (e) { setError(mensajeError(e)) } finally { setOcupado(false) }
  }

  // Siguiente paso que pide Cognito después de iniciar sesión o responder un reto.
  async function seguir({ isSignedIn, nextStep }) {
    if (isSignedIn || nextStep?.signInStep === 'DONE') { setClave(''); setCodigo(''); await cargarAcceso(); return }
    const pasoCognito = nextStep?.signInStep
    setCodigo('')
    if (pasoCognito === 'CONFIRM_SIGN_UP') { setPaso('codigo'); return }
    if (pasoCognito === 'CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED') { setClave(''); setPaso('nueva-clave'); return }
    if (pasoCognito === 'CONTINUE_SIGN_IN_WITH_TOTP_SETUP') {
      const detalles = nextStep.totpSetupDetails
      const uri = detalles.getSetupUri(NOMBRE_APP, correo.trim().toLowerCase()).toString()
      setTotp({ qr: await QRCode.toDataURL(uri, { margin: 1, width: 200 }), secreto: detalles.sharedSecret })
      setPaso('totp-alta'); return
    }
    if (pasoCognito === 'CONFIRM_SIGN_IN_WITH_TOTP_CODE') { setPaso('totp'); return }
    if (pasoCognito === 'RESET_PASSWORD') { setPaso('olvide'); return }
    throw new Error('Cognito pidió un paso que esta pantalla no conoce: ' + pasoCognito)
  }

  const ingresar = (e) => { e.preventDefault(); ejecutar(async () => seguir(await iniciarSesion(correo, clave))) }

  const crearCuenta = (e) => {
    e.preventDefault()
    if (!claveValida(clave)) { setError(REGLAS_CLAVE); return }
    ejecutar(async () => {
      await registrar({ nombre, correo, clave })
      claveRegistro.current = clave
      setAviso('Te enviamos un código a tu correo.'); setPaso('codigo')
    })
  }

  const confirmarCorreo = (e) => {
    e.preventDefault()
    ejecutar(async () => {
      await confirmarRegistro(correo, codigo)
      const guardada = claveRegistro.current || clave
      claveRegistro.current = ''
      if (!guardada) { setAviso('Correo verificado. Inicia sesión.'); setPaso('ingresar'); return }
      await seguir(await iniciarSesion(correo, guardada))
    })
  }

  const nuevaClave = (e) => {
    e.preventDefault()
    if (!claveValida(clave)) { setError(REGLAS_CLAVE); return }
    ejecutar(async () => seguir(await responderReto(clave)))
  }

  const codigoTotp = (e) => { e.preventDefault(); ejecutar(async () => seguir(await responderReto(codigo))) }

  const pedirRestablecer = (e) => {
    e.preventDefault()
    ejecutar(async () => { await olvideClave(correo); setAviso('Si la cuenta existe, te enviamos un código.'); setCodigo(''); setClave(''); setPaso('restablecer') })
  }

  const restablecer = (e) => {
    e.preventDefault()
    if (!claveValida(clave)) { setError(REGLAS_CLAVE); return }
    ejecutar(async () => { await restablecerClave(correo, codigo, clave); setClave(''); setAviso('Contraseña actualizada. Inicia sesión.'); setPaso('ingresar') })
  }

  const enviarSolicitud = (e) => {
    e.preventDefault()
    ejecutar(async () => { await solicitarAcceso(area.trim(), nombre.trim()); await cargarAcceso() })
  }

  const salir = () => ejecutar(async () => { await cerrarSesion(); setAcceso(null); setClave(''); setPaso('ingresar') })
  const ir = (destino) => { setError(''); setAviso(''); setCodigo(''); setPaso(destino) }

  const campoCorreo = (
    <label>Correo
      <input type="email" required autoComplete="email" maxLength={160} value={correo} onChange={(e) => setCorreo(e.target.value)} />
    </label>
  )
  const campoClave = (etiqueta, autocompletar) => (
    <label>{etiqueta}
      <input type="password" required autoComplete={autocompletar} value={clave} onChange={(e) => setClave(e.target.value)} />
      {autocompletar === 'new-password' && <span className="acceso-ayuda">{REGLAS_CLAVE}</span>}
    </label>
  )
  const campoCodigo = (etiqueta, digitos = 6) => (
    <label>{etiqueta}
      <input className="acceso-codigo" inputMode="numeric" autoComplete="one-time-code" required pattern={`\\d{${digitos}}`}
        maxLength={digitos} value={codigo} onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ''))} />
    </label>
  )
  const boton = (Icono, texto) => (
    <button type="submit" className="btn btn-primario btn-bloque" disabled={ocupado}><Icono size={20} />{ocupado ? 'Un momento…' : texto}</button>
  )

  let titulo = 'Data Steward'
  let contenido = null
  if (paso === 'cargando') {
    contenido = <p className="desc">Revisando tu sesión…</p>
  } else if (paso === 'ingresar') {
    contenido = (
      <>
        <p className="desc">Revisión de facturas y validación de registros contra políticas, con un agente de IA que recomienda y una persona que decide.</p>
        {expirada && <div style={{ marginBottom: 20 }}><Banner tipo="adv">Tu sesión expiró. Inicia sesión de nuevo</Banner></div>}
        <form className="acceso-form" onSubmit={ingresar}>
          {campoCorreo}
          {campoClave('Contraseña', 'current-password')}
          {boton(LogIn, 'Iniciar sesión')}
        </form>
        <div className="acceso-enlaces">
          <button type="button" className="link" onClick={() => ir('registro')}><UserPlus size={16} />Solicitar acceso</button>
          <button type="button" className="link" onClick={() => ir('olvide')}>Olvidé mi contraseña</button>
        </div>
      </>
    )
  } else if (paso === 'registro') {
    titulo = 'Solicita tu acceso'
    contenido = (
      <>
        <p className="desc">Crea tu cuenta y verifica tu correo. Un administrador revisará tu solicitud antes de que puedas entrar.</p>
        <form className="acceso-form" onSubmit={crearCuenta}>
          <label>Nombre completo<input required autoComplete="name" maxLength={100} value={nombre} onChange={(e) => setNombre(e.target.value)} /></label>
          {campoCorreo}
          {campoClave('Contraseña', 'new-password')}
          {boton(UserPlus, 'Crear cuenta')}
        </form>
        <button type="button" className="link" onClick={() => ir('ingresar')}>Ya tengo cuenta</button>
      </>
    )
  } else if (paso === 'codigo') {
    titulo = 'Verifica tu correo'
    contenido = (
      <>
        <p className="desc">Escribe el código de 6 dígitos que enviamos a <strong>{correo.trim().toLowerCase()}</strong>.</p>
        <form className="acceso-form" onSubmit={confirmarCorreo}>
          {campoCodigo('Código del correo')}
          {boton(MailCheck, 'Verificar')}
        </form>
        <button type="button" className="link" disabled={ocupado} onClick={() => ejecutar(async () => { await reenviarCodigo(correo); setAviso('Te enviamos un código nuevo.') })}>Reenviar código</button>
      </>
    )
  } else if (paso === 'nueva-clave') {
    titulo = 'Crea tu contraseña'
    contenido = (
      <>
        <p className="desc">Tu cuenta tiene una contraseña temporal. Elige una nueva para continuar.</p>
        <form className="acceso-form" onSubmit={nuevaClave}>
          {campoClave('Nueva contraseña', 'new-password')}
          {boton(KeyRound, 'Guardar contraseña')}
        </form>
      </>
    )
  } else if (paso === 'totp-alta') {
    titulo = 'Activa la verificación en dos pasos'
    contenido = (
      <>
        <p className="desc">Escanea el código con una app autenticadora (Google Authenticator, Microsoft Authenticator o Authy) y escribe el código de 6 dígitos que te muestre.</p>
        {totp && (
          <div className="acceso-qr">
            <img src={totp.qr} alt="Código QR para la app autenticadora" />
            <span className="acceso-secreto">{totp.secreto}</span>
          </div>
        )}
        <form className="acceso-form" onSubmit={codigoTotp}>
          {campoCodigo('Código de la app')}
          {boton(Smartphone, 'Activar')}
        </form>
      </>
    )
  } else if (paso === 'totp') {
    titulo = 'Verificación en dos pasos'
    contenido = (
      <form className="acceso-form" onSubmit={codigoTotp}>
        <p className="desc" style={{ margin: 0 }}>Escribe el código de 6 dígitos de tu app autenticadora.</p>
        {campoCodigo('Código de la app')}
        {boton(ShieldCheck, 'Verificar')}
      </form>
    )
  } else if (paso === 'olvide') {
    titulo = 'Restablece tu contraseña'
    contenido = (
      <>
        <form className="acceso-form" onSubmit={pedirRestablecer}>
          {campoCorreo}
          {boton(MailCheck, 'Enviar código')}
        </form>
        <button type="button" className="link" onClick={() => ir('ingresar')}>Volver</button>
      </>
    )
  } else if (paso === 'restablecer') {
    titulo = 'Restablece tu contraseña'
    contenido = (
      <>
        <form className="acceso-form" onSubmit={restablecer}>
          {campoCodigo('Código del correo')}
          {campoClave('Nueva contraseña', 'new-password')}
          {boton(KeyRound, 'Guardar contraseña')}
        </form>
        <button type="button" className="link" onClick={() => ir('ingresar')}>Volver</button>
      </>
    )
  } else if (paso === 'solicitud') {
    titulo = 'Completa tu solicitud'
    contenido = (
      <>
        <p className="desc">Tu correo está verificado. Dinos en qué área trabajas para que el administrador revise tu acceso.</p>
        <form className="acceso-form" onSubmit={enviarSolicitud}>
          <label>Nombre completo<input required minLength={2} maxLength={100} value={nombre} onChange={(e) => setNombre(e.target.value)} /></label>
          <label>Área o equipo<input required minLength={2} maxLength={100} value={area} onChange={(e) => setArea(e.target.value)} /></label>
          {boton(UserPlus, 'Enviar solicitud')}
        </form>
        <button type="button" className="link" onClick={salir}>Cerrar sesión</button>
      </>
    )
  } else if (paso === 'estado') {
    const rechazada = acceso?.estado === 'rechazada'
    titulo = rechazada ? 'Solicitud no aprobada' : 'Tu solicitud está en revisión'
    contenido = (
      <>
        <p className="desc">
          {rechazada
            ? 'El administrador revisó tu solicitud. Si crees que es un error, contáctalo.'
            : 'Un administrador la revisará. Esta pantalla se actualiza sola y te deja entrar en cuanto la aprueben.'}
        </p>
        <p><span className={`acceso-estado ${acceso?.estado || ''}`}>{rechazada ? <XCircle size={14} /> : <Clock size={14} />}&nbsp;{rechazada ? 'Rechazada' : 'Pendiente'}</span></p>
        {acceso?.area && <p className="muted">Área: {acceso.area}</p>}
        {acceso?.motivo && <p className="acceso-mensaje">Motivo: {acceso.motivo}</p>}
        <div className="acceso-enlaces">
          {!rechazada && <button type="button" className="link" disabled={ocupado} onClick={() => ejecutar(() => cargarAcceso(true))}>Revisar ahora</button>}
          <button type="button" className="link" onClick={salir}>Cerrar sesión</button>
        </div>
      </>
    )
  }

  return (
    <div className="login">
      <aside className="login-marca">
        <div className="logo-fila"><Logo size={60} />Data Steward</div>
        <Logo size={360} />
        <p>El agente extrae, consulta reglas y explica cada hallazgo con evidencia. Tú revisas y decides.</p>
      </aside>
      <main className="login-form">
        <div className="login-caja">
          <h1>{titulo}</h1>
          {aviso && <p className="acceso-mensaje" role="status">{aviso}</p>}
          {error && <p className="acceso-mensaje acceso-error" role="alert">{error}</p>}
          {contenido}
          <p className="proto">Prototipo · todos los datos son ficticios</p>
        </div>
      </main>
    </div>
  )
}
