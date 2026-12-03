"""Solicitudes de acceso: la persona pide entrar y un administrador aprueba o rechaza.

Flujo con Cognito (auto-registro):
1. La persona crea su cuenta y verifica su correo en Cognito. Entra sin grupo.
2. GET /api/me devuelve su estado; POST /api/solicitudes registra su área y deja la solicitud pendiente.
3. El administrador aprueba (grupo en Cognito + entidades que verá) o rechaza (sin grupo, cuenta deshabilitada).
Cada paso queda en la bitácora. Ningún endpoint acepta el rol ni el usuario en el cuerpo: salen del token.
"""

from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from steward_datos.contratos import ContextoUsuario
from steward_datos.db.models import EntidadReceptora, EventoBitacora, SolicitudAcceso, UsuarioEntidad
from steward_datos.db.sesion import sesion

from backend.api.autenticacion import Identidad, limpiar_cache_acceso, resolver_identidad, resolver_usuario
from backend.api.cognito_admin import ErrorCognito, administrador_cuentas

router = APIRouter(prefix="/api", tags=["Accesos"])

Rol = Literal["analista", "administrador"]
EstadoSolicitud = Literal["pendiente", "aprobada", "rechazada"]


def requerir_administrador(usuario: Annotated[ContextoUsuario, Depends(resolver_usuario)]) -> ContextoUsuario:
    if usuario.rol != "administrador":
        raise HTTPException(403, "Solo un administrador puede administrar accesos")
    return usuario


IdentidadActual = Annotated[Identidad, Depends(resolver_identidad)]
Administrador = Annotated[ContextoUsuario, Depends(requerir_administrador)]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MiAcceso(BaseModel):
    usuario_id: str
    correo: str | None
    nombre: str | None
    rol: Rol | None
    estado: Literal["sin_solicitud", "pendiente", "aprobada", "rechazada"]
    area: str | None = None
    motivo: str | None = None


class SolicitarAccesoEntrada(Entrada):
    area: str = Field(min_length=2, max_length=100)
    nombre: str | None = Field(default=None, min_length=2, max_length=100)


class SolicitudOut(BaseModel):
    usuario_id: str
    correo: str
    nombre: str
    area: str | None
    estado: EstadoSolicitud
    rol: Rol
    motivo: str | None
    revisado_por: str | None
    revisado_en: datetime | None
    creada_en: datetime
    entidades: list[str] = []


class ListarSolicitudesSalida(BaseModel):
    solicitudes: list[SolicitudOut]
    conteos: dict[str, int]


class AprobarEntrada(Entrada):
    rol: Rol = "analista"
    entidades: list[str] = Field(default_factory=list, max_length=50)


class RechazarEntrada(Entrada):
    motivo: str = Field(min_length=3, max_length=500)


class EntidadOut(BaseModel):
    rfc: str
    razon_social: str


def _salida(solicitud: SolicitudAcceso, entidades: list[str] | None = None) -> SolicitudOut:
    return SolicitudOut(
        usuario_id=solicitud.usuario_id, correo=solicitud.correo, nombre=solicitud.nombre, area=solicitud.area,
        estado=solicitud.estado, rol=solicitud.rol, motivo=solicitud.motivo, revisado_por=solicitud.revisado_por,
        revisado_en=solicitud.revisado_en, creada_en=solicitud.creada_en, entidades=entidades or [],
    )


def _bitacora(s, accion: str, tono: str, actor_id: str, actor_nombre: str, detalle: str, datos: dict) -> None:
    s.add(EventoBitacora(actor_tipo="usuario", actor_id=actor_id, actor_nombre=actor_nombre, accion=accion,
                         tono=tono, detalle=detalle, datos=datos))


# --- La persona que pide acceso ------------------------------------------------------------------------------------


@router.get("/me", response_model=MiAcceso)
def mi_acceso(identidad: IdentidadActual):
    with sesion() as s:
        solicitud = s.get(SolicitudAcceso, identidad.usuario_id)
    if solicitud is not None and solicitud.estado == "rechazada":
        estado = "rechazada"
    elif identidad.rol is not None:
        estado = "aprobada"
    else:
        estado = solicitud.estado if solicitud else "sin_solicitud"
    return MiAcceso(
        usuario_id=identidad.usuario_id,
        correo=identidad.correo or (solicitud.correo if solicitud else None),
        nombre=(solicitud.nombre if solicitud else None) or identidad.nombre,
        rol=identidad.rol if estado == "aprobada" else None,
        estado=estado,
        area=solicitud.area if solicitud else None,
        motivo=solicitud.motivo if solicitud and estado == "rechazada" else None,
    )


@router.post("/solicitudes", response_model=MiAcceso, status_code=201)
def solicitar_acceso(entrada: SolicitarAccesoEntrada, identidad: IdentidadActual):
    if identidad.rol is not None:
        raise HTTPException(409, "Ya tienes acceso")
    if not identidad.correo:
        raise HTTPException(422, "La cuenta no tiene un correo verificado")
    nombre = entrada.nombre or identidad.nombre
    if not nombre:
        raise HTTPException(422, "Indica tu nombre")

    try:
        with sesion() as s:
            solicitud = s.get(SolicitudAcceso, identidad.usuario_id, with_for_update=True)
            if solicitud is None:
                s.add(SolicitudAcceso(usuario_id=identidad.usuario_id, correo=identidad.correo, nombre=nombre,
                                      area=entrada.area))
                _bitacora(s, "acceso_solicitado", "info", identidad.usuario_id, nombre,
                          f"{nombre} solicitó acceso ({entrada.area}).", {"usuario_id": identidad.usuario_id})
            elif solicitud.estado == "pendiente":
                solicitud.nombre, solicitud.area, solicitud.actualizada_en = nombre, entrada.area, func.now()
            else:
                raise HTTPException(409, "Tu solicitud ya fue revisada. Contacta al administrador.")
    except IntegrityError as error:
        raise HTTPException(409, "Ya existe una solicitud con ese correo") from error

    return mi_acceso(identidad)


# --- El administrador ----------------------------------------------------------------------------------------------


@router.get("/admin/solicitudes", response_model=ListarSolicitudesSalida)
def listar_solicitudes(_admin: Administrador,
                       estado: Literal["pendiente", "aprobada", "rechazada", "todas"] = Query("pendiente")):
    with sesion() as s:
        consulta = select(SolicitudAcceso).order_by(SolicitudAcceso.creada_en.desc())
        if estado != "todas":
            consulta = consulta.where(SolicitudAcceso.estado == estado)
        solicitudes = list(s.scalars(consulta.limit(500)))
        ids = [x.usuario_id for x in solicitudes]
        entidades: dict[str, list[str]] = {}
        if ids:
            for usuario_id, rfc in s.execute(select(UsuarioEntidad.usuario_id, UsuarioEntidad.entidad_rfc)
                                             .where(UsuarioEntidad.usuario_id.in_(ids))
                                             .order_by(UsuarioEntidad.entidad_rfc)):
                entidades.setdefault(usuario_id, []).append(rfc)
        conteos = {e: 0 for e in ("pendiente", "aprobada", "rechazada")}
        conteos.update(dict(s.execute(select(SolicitudAcceso.estado, func.count()).group_by(SolicitudAcceso.estado)).all()))
    return ListarSolicitudesSalida(solicitudes=[_salida(x, entidades.get(x.usuario_id)) for x in solicitudes],
                                   conteos=conteos)


@router.get("/admin/entidades", response_model=list[EntidadOut])
def listar_entidades(_admin: Administrador):
    with sesion() as s:
        filas = s.execute(select(EntidadReceptora.rfc, EntidadReceptora.razon_social)
                          .order_by(EntidadReceptora.razon_social)).all()
    return [EntidadOut(rfc=rfc, razon_social=razon) for rfc, razon in filas]


@router.post("/admin/solicitudes/{usuario_id}/aprobar", response_model=SolicitudOut)
def aprobar_solicitud(usuario_id: str, entrada: AprobarEntrada, admin: Administrador):
    entidades = sorted({rfc.strip().upper() for rfc in entrada.entidades if rfc.strip()})
    if entrada.rol == "analista" and not entidades:
        raise HTTPException(422, "Asigna al menos una entidad: sin entidades el analista no ve ningún caso")

    with sesion() as s:
        solicitud = s.get(SolicitudAcceso, usuario_id, with_for_update=True)
        if solicitud is None:
            raise HTTPException(404, "Solicitud inexistente")
        if solicitud.estado != "pendiente":
            raise HTTPException(409, f"La solicitud ya está {solicitud.estado}")
        existentes = set(s.scalars(select(EntidadReceptora.rfc).where(EntidadReceptora.rfc.in_(entidades))))
        if faltantes := [rfc for rfc in entidades if rfc not in existentes]:
            raise HTTPException(422, f"Entidades inexistentes: {', '.join(faltantes)}")

        s.execute(delete(UsuarioEntidad).where(UsuarioEntidad.usuario_id == usuario_id))
        s.add_all(UsuarioEntidad(usuario_id=usuario_id, entidad_rfc=rfc) for rfc in entidades)
        solicitud.estado, solicitud.rol, solicitud.motivo = "aprobada", entrada.rol, None
        solicitud.revisado_por, solicitud.revisado_en = admin.usuario_id, datetime.now(timezone.utc)
        solicitud.actualizada_en = func.now()
        _bitacora(s, "acceso_aprobado", "exito", admin.usuario_id, admin.usuario_id,
                  f"Acceso aprobado para {solicitud.nombre} como {entrada.rol}.",
                  {"usuario_id": usuario_id, "rol": entrada.rol, "entidades": entidades})
        s.flush()

        # Cognito al final y dentro de la transacción: si falla, la base no cambia.
        try:
            administrador_cuentas().aprobar(usuario_id, entrada.rol)
        except ErrorCognito as error:
            raise HTTPException(502, "No se pudo asignar el grupo en Cognito; la solicitud sigue pendiente") from error
        salida = _salida(solicitud, entidades)

    limpiar_cache_acceso(usuario_id)
    return salida


@router.post("/admin/solicitudes/{usuario_id}/rechazar", response_model=SolicitudOut)
def rechazar_solicitud(usuario_id: str, entrada: RechazarEntrada, admin: Administrador):
    if usuario_id == admin.usuario_id:
        raise HTTPException(409, "No puedes revocar tu propio acceso")

    with sesion() as s:
        solicitud = s.get(SolicitudAcceso, usuario_id, with_for_update=True)
        if solicitud is None:
            raise HTTPException(404, "Solicitud inexistente")
        if solicitud.estado == "rechazada":
            raise HTTPException(409, "La solicitud ya está rechazada")
        anterior = solicitud.estado

        s.execute(delete(UsuarioEntidad).where(UsuarioEntidad.usuario_id == usuario_id))
        solicitud.estado, solicitud.motivo = "rechazada", entrada.motivo
        solicitud.revisado_por, solicitud.revisado_en = admin.usuario_id, datetime.now(timezone.utc)
        solicitud.actualizada_en = func.now()
        accion = "Acceso revocado" if anterior == "aprobada" else "Solicitud rechazada"
        _bitacora(s, "acceso_rechazado", "adv", admin.usuario_id, admin.usuario_id,
                  f"{accion} para {solicitud.nombre}: {entrada.motivo}",
                  {"usuario_id": usuario_id, "estado_anterior": anterior})
        s.flush()

        try:
            administrador_cuentas().revocar(usuario_id)
        except ErrorCognito as error:
            raise HTTPException(502, "No se pudo deshabilitar la cuenta en Cognito; no se cambió nada") from error
        salida = _salida(solicitud)

    limpiar_cache_acceso(usuario_id)
    return salida
