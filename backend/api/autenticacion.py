
"""Autenticación del backend: desarrollo local o Amazon Cognito.

Dos pasos separados:
- resolver_identidad: quién eres. Basta un token válido (o X-Usuario en dev), aunque todavía no tengas grupo. La usan
  /api/me y la solicitud de acceso.
- resolver_usuario: qué puedes hacer. Exige un rol y, con Cognito, que la solicitud no esté rechazada. La usan todos
  los demás endpoints.
"""

import os
import time
from dataclasses import dataclass
from functools import lru_cache
from threading import Lock

import jwt
from fastapi import Header, HTTPException
from jwt import PyJWKClient, PyJWTError
from jwt.exceptions import PyJWKClientError
from sqlalchemy import select
from steward_datos.contratos import ContextoUsuario
from steward_datos.db.models import SolicitudAcceso
from steward_datos.db.sesion import sesion

ROLES_VALIDOS = {"analista", "administrador"}
CACHE_ACCESO_SEGUNDOS = 30


@dataclass(frozen=True)
class Identidad:
    """Usuario autenticado. rol es None mientras su solicitud no se aprueba (cuenta sin grupo en Cognito)."""

    usuario_id: str
    rol: str | None
    correo: str | None = None
    nombre: str | None = None


def _error_autenticacion() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="No fue posible autenticar al usuario",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _error_autorizacion() -> HTTPException:
    return HTTPException(
        status_code=403,
        detail="El usuario no tiene un rol válido asignado",
    )


def _obtener_issuer() -> str:
    region = os.getenv("AWS_REGION", "us-east-1")
    user_pool_id = os.getenv("COGNITO_USER_POOL_ID", "").strip()

    if not user_pool_id:
        raise HTTPException(
            status_code=503,
            detail="Falta configurar COGNITO_USER_POOL_ID",
        )

    return f"https://cognito-idp.{region}.amazonaws.com/{user_pool_id}"


@lru_cache(maxsize=4)
def _cliente_jwks(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_keys=True)


def _identidad_desde_cognito(token: str) -> Identidad:
    issuer = _obtener_issuer()
    client_id = os.getenv("COGNITO_CLIENT_ID", "").strip()

    if not client_id:
        raise HTTPException(
            status_code=503,
            detail="Falta configurar COGNITO_CLIENT_ID",
        )

    try:
        jwks = _cliente_jwks(f"{issuer}/.well-known/jwks.json")
        signing_key = jwks.get_signing_key_from_jwt(token)

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer,
            audience=client_id,
            leeway=30,
            options={
                "require": [
                    "exp",
                    "iat",
                    "iss",
                    "sub",
                    "aud",
                    "token_use",
                ],
            },
        )
    except (PyJWTError, PyJWKClientError, OSError, TimeoutError) as error:
        raise _error_autenticacion() from error

    if claims.get("token_use") != "id":
        raise _error_autenticacion()

    usuario_id = claims.get("sub")
    if not isinstance(usuario_id, str) or not usuario_id:
        raise _error_autenticacion()

    grupos = claims.get("cognito:groups", [])

    if not isinstance(grupos, list):
        raise _error_autorizacion()

    roles = set(grupos) & ROLES_VALIDOS

    # Sin grupo es una cuenta con solicitud pendiente; con dos roles a la vez es un error de configuración.
    if len(roles) > 1:
        raise _error_autorizacion()

    correo = claims.get("email")
    nombre = claims.get("name")
    return Identidad(
        usuario_id=usuario_id,
        rol=roles.pop() if roles else None,
        correo=correo if isinstance(correo, str) else None,
        nombre=nombre if isinstance(nombre, str) else None,
    )


def _modo() -> str:
    return os.getenv("AUTH_MODE", "").strip().lower()


def resolver_identidad(
    authorization: str | None = Header(default=None),
    x_usuario: str | None = Header(default=None, alias="X-Usuario"),
    x_rol: str | None = Header(default=None, alias="X-Rol"),
) -> Identidad:
    """Quién hace la petición. No exige rol."""

    modo = _modo()

    if modo == "dev":
        if not x_usuario:
            raise _error_autenticacion()

        if x_rol is not None and x_rol not in ROLES_VALIDOS:
            raise _error_autorizacion()

        return Identidad(usuario_id=x_usuario, rol=x_rol, correo=f"{x_usuario}@dev.local", nombre=x_usuario)

    if modo == "cognito":
        if not authorization:
            raise _error_autenticacion()

        esquema, separador, token = authorization.partition(" ")

        if (
            not separador
            or esquema.lower() != "bearer"
            or not token.strip()
        ):
            raise _error_autenticacion()

        return _identidad_desde_cognito(token.strip())

    raise HTTPException(
        status_code=503,
        detail="AUTH_MODE no está configurado correctamente",
    )


_cache_acceso: dict[str, tuple[float, bool]] = {}
_cache_lock = Lock()


def limpiar_cache_acceso(usuario_id: str | None = None) -> None:
    """Olvida la verificación guardada (al aprobar o rechazar, para que surta efecto de inmediato en esta instancia)."""
    with _cache_lock:
        if usuario_id is None:
            _cache_acceso.clear()
        else:
            _cache_acceso.pop(usuario_id, None)


def _acceso_vigente(usuario_id: str) -> bool:
    """False si la solicitud del usuario fue rechazada. Una cuenta sin solicitud (por ejemplo, el primer administrador,
    creado con la CLI) depende solo de su grupo en Cognito. Se guarda unos segundos para no consultar en cada petición."""
    ahora = time.monotonic()
    with _cache_lock:
        guardado = _cache_acceso.get(usuario_id)
        if guardado and ahora - guardado[0] < CACHE_ACCESO_SEGUNDOS:
            return guardado[1]

    with sesion() as s:
        estado = s.execute(
            select(SolicitudAcceso.estado).where(SolicitudAcceso.usuario_id == usuario_id)
        ).scalar_one_or_none()
    vigente = estado != "rechazada"

    with _cache_lock:
        _cache_acceso[usuario_id] = (ahora, vigente)
    return vigente


def resolver_usuario(
    authorization: str | None = Header(default=None),
    x_usuario: str | None = Header(default=None, alias="X-Usuario"),
    x_rol: str | None = Header(default=None, alias="X-Rol"),
) -> ContextoUsuario:
    """Identidad con un rol autorizado: la dependencia de todos los endpoints de negocio."""

    identidad = resolver_identidad(authorization=authorization, x_usuario=x_usuario, x_rol=x_rol)

    if identidad.rol is None:
        if _modo() == "dev":
            raise _error_autenticacion()  # en dev el rol viene en X-Rol: sin él la petición está incompleta
        raise HTTPException(status_code=403, detail="Tu solicitud de acceso todavía no ha sido aprobada")

    if _modo() == "cognito" and not _acceso_vigente(identidad.usuario_id):
        raise HTTPException(status_code=403, detail="Tu acceso fue revocado")

    try:
        return ContextoUsuario(usuario_id=identidad.usuario_id, rol=identidad.rol)
    except Exception as error:
        raise _error_autenticacion() from error
