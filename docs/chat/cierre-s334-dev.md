# Cierre de S3-34 y comprobación de S3-35

El chat global y contextual ya están integrados en dev. Este cambio añade evidencia reproducible contra el despliegue, sin MSW y sin sustituir la API por mocks.

## Ejecución desde frontend

```powershell
$env:S334_WEB = "https://data-steward-dev.vercel.app"
$env:S334_API = "https://api-dev.cem-steward.online"
$env:S334_CASO = "F-1042"
$env:S334_USUARIO = "dev-ana"
npx.cmd playwright test --config playwright.s334-dev.config.js
```

La página debe tener el chat real habilitado, login de desarrollo existente (no el prototipo de aprobación), API disponible y caso accesible a dev-ana. Si cambia el origen público de la API, configurar S334_API. El usuario indicado debe coincidir con el de la sesión del frontend. Las pruebas crean dos conversaciones y guardan sus mensajes; no cambian las decisiones de casos ni suben documentos.

Comprueba eventos SSE, respuesta no simulada, línea de pasos y resumen desplegable, fuentes e historial persistido. Para la pregunta del caso exige consultar_caso y consultar_bitacora, regla y evidencia. No supone un número fijo de pasos ni cifras determinadas: el agente y la base pueden evolucionar.

## Evidencia y estado

- S3-34: pendiente de ejecución satisfactoria contra el entorno compartido.
- S3-35: código integrado por #55 y conservado en dev; pendiente de validación compartida con estas pruebas.
- No marcar tareas listas solamente porque compile o pasen los tests simulados.
- Reporte: playwright-report; adjunto evidencia-s334.json por prueba satisfactoria.
- Si la API o el modelo no responden, registrar la indisponibilidad y repetir al restablecerlos. No convertir ese resultado en una aprobación ni saltar las pruebas.

Esta prueba se ejecuta aparte de los tests normales para que el CI de código no dependa de servicios externos encendidos. Para incorporar una ejecución automática contra dev, acordar con infraestructura los horarios y disponibilidad del modelo.

## Revisión del 28 de noviembre de 2026

Intento contra https://api-dev.cem-steward.online/api/health: las dos pruebas terminaron por timeout de 15 segundos en el chequeo de salud. No se llegó a validar el chat compartido. Confirmar con infraestructura la URL vigente y que backend, base de datos, MCP y modelo estén disponibles antes de repetir. Este resultado no demuestra un fallo del frontend.
