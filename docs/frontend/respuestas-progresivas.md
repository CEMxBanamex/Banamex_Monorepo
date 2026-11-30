# Tiempo y presentación progresiva del asistente

Cada turno muestra «Respuesta en X.X s», medido en el navegador desde el envío hasta recibir el evento SSE final. Incluye la creación de conversación y el transporte. No es un tiempo estimado ni se modifica durante la animación; la duración del backend se conserva en el resumen de pasos.

El texto aparece progresivamente después de recibirlo, con una duración máxima de 4.5 segundos y opción «Mostrar respuesta completa». Es una presentación local: no se afirma que el servidor transmita tokens individuales. El contrato SSE y el mensaje completo persistido no cambian.

Se respetan caracteres Unicode y la preferencia de reducir movimiento. Los lectores de pantalla reciben la respuesta completa una vez. Los temporizadores se limpian al desmontar el componente.

Pruebas de interfaz: npx.cmd playwright test. Accesos de demostración: npx.cmd playwright test --config playwright.acceso.config.js. La configuración normal fuerza VITE_ACCESO_DEMO=false para que no dependa de variables sobrantes en PowerShell.
