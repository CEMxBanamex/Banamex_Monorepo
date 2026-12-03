"""Acciones de administrador sobre el user pool de Cognito (aprobar y revocar accesos).

Con el login por correo de Cognito, el Username de cada cuenta es su sub, así que se usa el mismo identificador
que llega en el token. En AUTH_MODE=dev no hay user pool: las acciones solo se registran en el log.
"""

import logging
import os
from functools import lru_cache
from typing import Protocol

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)


class ErrorCognito(Exception):
    """Cognito rechazó la operación o no respondió."""


class AdministradorCuentas(Protocol):
    def aprobar(self, usuario_id: str, rol: str) -> None: ...
    def revocar(self, usuario_id: str) -> None: ...


class CognitoReal:
    def __init__(self, user_pool_id: str, region: str):
        self.pool = user_pool_id
        self.cliente = boto3.client("cognito-idp", region_name=region)

    def _llamar(self, operacion: str, **parametros) -> dict:
        try:
            return getattr(self.cliente, operacion)(UserPoolId=self.pool, **parametros)
        except (ClientError, BotoCoreError) as error:
            logger.exception("Cognito %s falló", operacion)
            raise ErrorCognito(f"Cognito no pudo completar {operacion}") from error

    def _grupos(self, usuario_id: str) -> list[str]:
        respuesta = self._llamar("admin_list_groups_for_user", Username=usuario_id)
        return [g["GroupName"] for g in respuesta.get("Groups", [])]

    def aprobar(self, usuario_id: str, rol: str) -> None:
        # Un solo rol: si tenía otro grupo, se quita (el backend rechaza tokens con dos roles).
        for grupo in self._grupos(usuario_id):
            if grupo != rol:
                self._llamar("admin_remove_user_from_group", Username=usuario_id, GroupName=grupo)
        self._llamar("admin_enable_user", Username=usuario_id)
        self._llamar("admin_add_user_to_group", Username=usuario_id, GroupName=rol)

    def revocar(self, usuario_id: str) -> None:
        for grupo in self._grupos(usuario_id):
            self._llamar("admin_remove_user_from_group", Username=usuario_id, GroupName=grupo)
        self._llamar("admin_disable_user", Username=usuario_id)
        # Invalida los refresh tokens: la sesión no se puede renovar. Los tokens vigentes los corta la solicitud
        # rechazada en la base (resolver_usuario).
        self._llamar("admin_user_global_sign_out", Username=usuario_id)


class CognitoSimulado:
    """AUTH_MODE=dev: no hay user pool; el rol viene en X-Rol."""

    def aprobar(self, usuario_id: str, rol: str) -> None:
        logger.info("dev: se aprobaría a %s con el grupo %s", usuario_id, rol)

    def revocar(self, usuario_id: str) -> None:
        logger.info("dev: se revocaría el acceso de %s", usuario_id)


@lru_cache(maxsize=1)
def _cognito_real(user_pool_id: str, region: str) -> CognitoReal:
    return CognitoReal(user_pool_id, region)


def administrador_cuentas() -> AdministradorCuentas:
    if os.getenv("AUTH_MODE", "").strip().lower() != "cognito":
        return CognitoSimulado()
    pool = os.getenv("COGNITO_USER_POOL_ID", "").strip()
    if not pool:
        raise ErrorCognito("Falta configurar COGNITO_USER_POOL_ID")
    return _cognito_real(pool, os.getenv("AWS_REGION", "us-east-1"))
