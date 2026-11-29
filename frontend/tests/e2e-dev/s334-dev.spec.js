import { test, expect } from '@playwright/test'

const api = (process.env.S334_API || 'https://api-dev.cem-steward.online').replace(/\/+$/, '')
const casoId = process.env.S334_CASO || 'F-1042'
const identidad = { 'X-Usuario': process.env.S334_USUARIO || 'dev-ana', 'X-Rol': 'analista' }

function eventosSSE(texto) {
  return texto.trim().split(/\r?\n\r?\n/).flatMap(bloque => {
    const lineas = bloque.split(/\r?\n/)
    const nombre = lineas.find(l => l.startsWith('event:'))?.slice(6).trim()
    const datos = lineas.filter(l => l.startsWith('data:')).map(l => l.slice(5).trimStart()).join('\n')
    return datos ? [{ nombre, datos: JSON.parse(datos) }] : []
  })
}

for (const contextual of [false, true]) {
  test(contextual ? 'S3-34 y S3-35: caso con fuentes, pasos e historial reales' : 'S3-34: chat global sin MSW, pasos e historial reales', async ({ page, request }, testInfo) => {
    const salud = await request.get(api + '/api/health', { timeout: 15000 })
    expect(salud.ok(), 'La API compartida debe estar disponible').toBeTruthy()
    await page.goto('/')
    await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click()
    if (contextual) {
      await page.getByRole('row').filter({ hasText: casoId }).click()
    }
    await page.getByRole('button', { name: 'Abrir asistente', exact: true }).click()
    const panel = page.getByRole('region', { name: 'Asistente de consultas' })
    const pregunta = contextual ? `¿Por qué se rechazó la factura ${casoId}?` : 'Consulta las reglas de calidad de datos'
    const creada = page.waitForResponse(r => r.url().endsWith('/api/chat/conversaciones') && r.request().method() === 'POST')
    const transmitida = page.waitForResponse(r => r.url().endsWith('/api/chat/stream') && r.request().method() === 'POST')
    await panel.getByLabel('Tu pregunta').fill(pregunta)
    await panel.getByRole('button', { name: 'Enviar', exact: true }).click()
    const alta = await creada
    expect(alta.status()).toBe(201)
    const conversacion = await alta.json()
    const respuesta = await transmitida
    expect(respuesta.status()).toBe(200)
    expect(respuesta.headers()['content-type']).toContain('text/event-stream')
    const eventos = eventosSSE(await respuesta.text())
    const pasos = eventos.filter(e => e.nombre === 'paso').map(e => e.datos)
    expect(pasos.length).toBeGreaterThan(0)
    expect(pasos.some(p => p.estado === 'error')).toBeFalsy()
    expect(pasos.some(p => p.estado === 'completado')).toBeTruthy()
    const finales = eventos.filter(e => e.nombre === 'respuesta')
    expect(finales).toHaveLength(1)
    const final = finales[0].datos
    expect(final.simulado).toBe(false)
    expect(final.respuesta.trim().length).toBeGreaterThan(0)
    expect(final.fuentes).toContain(contextual ? 'consultar_caso' : 'consultar_calidad')
    if (contextual) {
      expect(final.fuentes).toContain('consultar_bitacora')
      expect(final.caso_id).toBe(casoId)
      expect(final.respuesta).toMatch(/R-\d+/)
      expect(final.respuesta).toMatch(/evidencia|página|pagina|total|fecha/i)
    }
    const salida = panel.locator('.asistente-respuesta')
    await expect(salida).toContainText(final.respuesta)
    await expect(salida).not.toContainText('Asistente · simulación')
    const resumen = panel.getByRole('button', { name: /\d+ pasos/ })
    await expect(resumen).toBeVisible()
    await resumen.click()
    await expect(panel.locator('.asistente-pasos')).toBeVisible()
    await expect(panel.locator('.asistente-pasos li')).toHaveCount(new Set(pasos.map(p => p.id)).size)
    const historial = await request.get(`${api}/api/chat/conversaciones/${conversacion.id}/mensajes`, { headers: identidad })
    expect(historial.status()).toBe(200)
    const mensajes = (await historial.json()).mensajes
    expect(mensajes.map(m => m.rol)).toEqual(['usuario', 'asistente'])
    expect(mensajes[0].contenido).toBe(pregunta)
    expect(mensajes[1].contenido).toBe(final.respuesta)
    expect(mensajes[1].pasos).toHaveLength(pasos.length)
    expect(await page.evaluate(() => navigator.serviceWorker.controller === null)).toBeTruthy()
    await testInfo.attach('evidencia-s334.json', { contentType: 'application/json', body: Buffer.from(JSON.stringify({ fecha: new Date().toISOString(), web: testInfo.project.use.baseURL, api, conversacion: conversacion.id, caso: contextual ? casoId : null, pasos: pasos.length, fuentes: final.fuentes, simulado: final.simulado }, null, 2)) })
  })
}
