# Autenticación con Cognito en el frontend

El frontend usa Amazon Cognito (Amplify v6) **solo si el build trae** `VITE_COGNITO_USER_POOL_ID` y `VITE_COGNITO_CLIENT_ID`. Sin ellas sigue como antes: usuario fijo `VITE_API_DEV_USUARIO` y backend en `AUTH_MODE=dev`.

## Flujo de una persona nueva

1. **Solicitar acceso:** nombre, correo y contraseña. Cognito envía un código al correo.
2. **Verificar correo** con el código. La sesión se abre sola.
3. **Activar la verificación en dos pasos:** escanear el QR con una app autenticadora y escribir su código (MFA TOTP obligatorio).
4. **Completar la solicitud** con el área (`POST /api/solicitudes`). Queda **pendiente**.
5. La pantalla revisa `/api/me` cada 15 s con un token nuevo. Cuando el administrador aprueba, entra sola.

La primera cuenta de administrador se crea con la CLI (`admin-create-user`, sin contraseña): Cognito envía una contraseña temporal y en el primer inicio de sesión se pide una nueva y el alta del TOTP.

## Panel del administrador

Menú **Accesos**, visible solo si `/api/me` devuelve `rol: administrador`:

- Solicitudes pendientes, aprobadas y rechazadas, con búsqueda.
- **Aprobar:** rol y, para un analista, las entidades que verá (obligatorio).
- **Rechazar** o **revocar** un acceso aprobado: pide un motivo, que ve la persona.

Los permisos los valida el backend; el frontend solo muestra lo que devuelve la API.

## Archivos

| Archivo | Qué hace |
|---|---|
| `src/auth.js` | Configura Amplify, obtiene el id token y traduce los errores de Cognito |
| `src/api.js` | Manda `Authorization: Bearer <id token>`; un 401 regresa al inicio de sesión |
| `src/screens/Acceso.jsx` | Inicio de sesión, registro, código de correo, nueva contraseña, TOTP, solicitud y estado |
| `src/screens/AdminAccesos.jsx` | Panel de solicitudes del administrador |

Los estilos parten del prototipo de Mauricio (PR 63).

## Activarlo en un ambiente

El backend y el frontend cambian **juntos**: si solo cambia uno, la API rechaza las peticiones.

1. Variables del repo (Settings → Secrets and variables → Actions → Variables): `COGNITO_USER_POOL_ID_DEV` y `COGNITO_CLIENT_ID_DEV` (o `_PROD`), con los valores de `terraform -chdir=infra/terraform/envs/shared output`.
2. `aws ssm put-parameter --name /dsa/<env>/auth_mode --value cognito --overwrite` (o `auth_mode = "cognito"` en `envs/<env>/terraform.tfvars`).
3. Volver a desplegar el ambiente (Actions → Deploy dev, o la promoción a prod).

## En local

`frontend/.env.local` (no se versiona):

```
VITE_COGNITO_USER_POOL_ID=<user pool>
VITE_COGNITO_CLIENT_ID=<cliente>
VITE_API_URL=http://localhost:8000
VITE_CHAT_REAL=true
```

Y el backend con `AUTH_MODE=cognito`, `COGNITO_USER_POOL_ID` y `COGNITO_CLIENT_ID` en `.env`. Para aprobar o rechazar desde local, el contenedor del backend necesita credenciales de AWS con permiso sobre el user pool.
