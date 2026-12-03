import { useCallback, useEffect, useMemo, useState } from 'react'
import { Check, RefreshCw, Search, ShieldCheck, X } from 'lucide-react'
import { aprobarSolicitud, listarEntidades, listarSolicitudes, rechazarSolicitud } from '../api.js'
import './Accesos.css'

const ESTADOS = [['pendiente', 'Pendientes'], ['aprobada', 'Aprobadas'], ['rechazada', 'Rechazadas']]
const ETIQUETA = { pendiente: 'Pendiente', aprobada: 'Aprobada', rechazada: 'Rechazada' }
const fecha = (iso) => (iso ? new Date(iso).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' }) : '')

/** Solicitudes de acceso para el administrador. Los permisos los valida el backend; aquí solo se muestran y se piden. */
export default function AdminAccesos({ toast, usuarioId }) {
  const [estado, setEstado] = useState('pendiente')
  const [datos, setDatos] = useState({ solicitudes: [], conteos: {} })
  const [entidades, setEntidades] = useState([])
  const [busqueda, setBusqueda] = useState('')
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [abierta, setAbierta] = useState(null) // { solicitud, modo: 'aprobar' | 'rechazar' }
  const [rol, setRol] = useState('analista')
  const [elegidas, setElegidas] = useState([])
  const [motivo, setMotivo] = useState('')
  const [enviando, setEnviando] = useState(false)

  const cargar = useCallback(async () => {
    setCargando(true); setError('')
    try { setDatos(await listarSolicitudes(estado)) } catch (e) { setError(e.message) } finally { setCargando(false) }
  }, [estado])

  useEffect(() => { cargar() }, [cargar])
  useEffect(() => { listarEntidades().then(setEntidades).catch(() => setEntidades([])) }, [])

  const visibles = useMemo(() => {
    const q = busqueda.trim().toLowerCase()
    if (!q) return datos.solicitudes
    return datos.solicitudes.filter((s) => [s.nombre, s.correo, s.area || ''].some((v) => v.toLowerCase().includes(q)))
  }, [datos, busqueda])

  function abrir(solicitud, modo) {
    setAbierta({ solicitud, modo }); setRol(solicitud.rol || 'analista'); setElegidas(solicitud.entidades || []); setMotivo(''); setError('')
  }

  async function decidir() {
    const { solicitud, modo } = abierta
    setEnviando(true); setError('')
    try {
      if (modo === 'aprobar') {
        await aprobarSolicitud(solicitud.usuario_id, { rol, entidades: rol === 'analista' ? elegidas : [] })
        toast?.({ tipo: 'exito', texto: `Acceso aprobado para ${solicitud.nombre}` })
      } else {
        await rechazarSolicitud(solicitud.usuario_id, motivo.trim())
        toast?.({ tipo: 'exito', texto: solicitud.estado === 'aprobada' ? `Acceso revocado para ${solicitud.nombre}` : `Solicitud de ${solicitud.nombre} rechazada` })
      }
      setAbierta(null)
      await cargar()
    } catch (e) {
      setError(e.message)
    } finally {
      setEnviando(false)
    }
  }

  const alternar = (rfc) => setElegidas((xs) => (xs.includes(rfc) ? xs.filter((x) => x !== rfc) : [...xs, rfc]))
  const puedeAprobar = rol === 'administrador' || elegidas.length > 0
  const puedeRechazar = motivo.trim().length >= 3

  return (
    <main className="main acceso-admin">
      <div className="acceso-titulo">
        <div>
          <h1>Solicitudes de acceso</h1>
          <p>Aprueba a quien pidió entrar y elige qué entidades verá, o rechaza con un motivo. Todo queda en la bitácora.</p>
        </div>
        <button className="btn" onClick={cargar} disabled={cargando}><RefreshCw size={17} />Actualizar</button>
      </div>

      <div className="acceso-estadisticas" role="tablist" aria-label="Filtrar por estado">
        {ESTADOS.map(([valor, texto]) => (
          <button key={valor} role="tab" aria-selected={estado === valor} className={estado === valor ? 'activo' : ''} onClick={() => { setEstado(valor); setAbierta(null) }}>
            <span>{texto}</span><strong>{datos.conteos?.[valor] ?? 0}</strong>
          </button>
        ))}
      </div>

      <label className="acceso-busqueda"><Search size={18} />
        <input aria-label="Buscar solicitudes" placeholder="Buscar por nombre, correo o área" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
      </label>

      {error && <p className="acceso-mensaje acceso-error" role="alert">{error}</p>}

      <div className="acceso-lista">
        {cargando ? <div className="acceso-vacio">Cargando solicitudes…</div>
          : visibles.length === 0 ? <div className="acceso-vacio"><ShieldCheck size={32} /><p>No hay solicitudes {ETIQUETA[estado].toLowerCase()}s{busqueda ? ' con esa búsqueda' : ''}.</p></div>
            : visibles.map((s) => (
              <article className="acceso-solicitud" key={s.usuario_id}>
                <div>
                  <h2>{s.nombre}</h2>
                  <p>{s.correo}{s.area ? ` · ${s.area}` : ''}</p>
                  <p>Solicitó el {fecha(s.creada_en)}</p>
                  {s.estado !== 'pendiente' && (
                    <p>
                      <span className={`acceso-estado ${s.estado}`}>{ETIQUETA[s.estado]}{s.estado === 'aprobada' ? ` · ${s.rol}` : ''}</span>
                      {s.revisado_en && ` el ${fecha(s.revisado_en)}`}
                    </p>
                  )}
                  {s.entidades?.length > 0 && <p>Entidades: {s.entidades.join(', ')}</p>}
                  {s.motivo && <p>Motivo: {s.motivo}</p>}
                </div>
                <div className="acceso-botones">
                  {s.estado === 'pendiente' && <button className="btn btn-primario" onClick={() => abrir(s, 'aprobar')}><Check size={17} />Aprobar</button>}
                  {s.estado === 'pendiente' && <button className="btn" onClick={() => abrir(s, 'rechazar')}><X size={17} />Rechazar</button>}
                  {s.estado === 'aprobada' && s.usuario_id !== usuarioId && <button className="btn acceso-btn-peligro" onClick={() => abrir(s, 'rechazar')}><X size={17} />Revocar acceso</button>}
                </div>
              </article>
            ))}
      </div>

      {abierta && (
        <section className="acceso-revision" aria-label="Decidir solicitud">
          <h2>{abierta.modo === 'aprobar' ? `Aprobar a ${abierta.solicitud.nombre}` : abierta.solicitud.estado === 'aprobada' ? `Revocar el acceso de ${abierta.solicitud.nombre}` : `Rechazar a ${abierta.solicitud.nombre}`}</h2>
          {abierta.modo === 'aprobar' ? (
            <>
              <label>Rol
                <select value={rol} onChange={(e) => setRol(e.target.value)}>
                  <option value="analista">Analista: revisa y decide casos de sus entidades</option>
                  <option value="administrador">Administrador: ve todo y administra accesos</option>
                </select>
              </label>
              {rol === 'analista' && (
                <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
                  <legend style={{ fontWeight: 600, fontSize: 14, marginBottom: 8 }}>Entidades que verá ({elegidas.length})</legend>
                  <div className="acceso-entidades">
                    {entidades.map((e) => (
                      <label key={e.rfc}>
                        <input type="checkbox" checked={elegidas.includes(e.rfc)} onChange={() => alternar(e.rfc)} />
                        <span>{e.razon_social}<small>{e.rfc}</small></span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}
            </>
          ) : (
            <label>Motivo (lo verá la persona)
              <textarea rows={3} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
            </label>
          )}
          <div className="acceso-botones">
            {abierta.modo === 'aprobar'
              ? <button className="btn btn-primario" disabled={enviando || !puedeAprobar} onClick={decidir}><Check size={17} />{enviando ? 'Aprobando…' : 'Aprobar acceso'}</button>
              : <button className="btn acceso-btn-peligro" disabled={enviando || !puedeRechazar} onClick={decidir}><X size={17} />{enviando ? 'Guardando…' : abierta.solicitud.estado === 'aprobada' ? 'Revocar acceso' : 'Rechazar solicitud'}</button>}
            <button className="btn" onClick={() => setAbierta(null)} disabled={enviando}>Cancelar</button>
          </div>
        </section>
      )}
    </main>
  )
}
