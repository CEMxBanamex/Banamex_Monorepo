import { test, expect } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click()
  await page.getByRole('button', { name: 'Abrir asistente', exact: true }).click()
})

test('mide la consulta, revela texto y permite completarlo sin alterar el tiempo', async ({ page }) => {
  await page.getByLabel('Tu pregunta').fill('Hola')
  await page.getByRole('button', { name: 'Enviar', exact: true }).click()
  const texto = page.locator('.respuesta-progresiva')
  await expect(texto).toHaveAttribute('data-escribiendo', 'true')
  const tiempo = page.getByLabel('Tiempo de consulta')
  await expect(tiempo).toHaveText(/Respuesta en \d+\.\d s/)
  const antes = await tiempo.textContent()
  await expect.poll(() => texto.textContent()).not.toBe('')
  await page.getByRole('button', { name: 'Mostrar respuesta completa' }).click()
  await expect(texto).toHaveAttribute('data-escribiendo', 'false')
  await expect(texto).toContainText('respuesta simulada')
  await expect(tiempo).toHaveText(antes)
})

test('con movimiento reducido muestra todo y conserva la duración por turno', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  for (const pregunta of ['Hola', 'fuentes']) {
    await page.getByLabel('Tu pregunta').fill(pregunta)
    await page.getByRole('button', { name: 'Enviar', exact: true }).click()
    await expect(page.locator('.asistente-turno')).toHaveCount(pregunta === 'Hola' ? 1 : 2)
    await expect(page.locator('.respuesta-progresiva')).toHaveCount(pregunta === 'Hola' ? 1 : 2)
    await expect(page.locator('.respuesta-progresiva').last()).toHaveAttribute('data-escribiendo', 'false')
    await expect(page.getByLabel('Tu pregunta')).toBeEnabled()
  }
  await expect(page.getByLabel('Tiempo de consulta')).toHaveCount(2)
})
