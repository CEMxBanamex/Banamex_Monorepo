"""Aislamiento por usuario impuesto por la base (migración 0004).

Las pruebas toman el rol real del servidor MCP (steward_mcp) dentro de la transacción y consultan las tablas base
directamente, sin pasar por las vistas: así se comprueba que una tool mal escrita no puede saltarse la seguridad
por fila.
"""
from contextlib import contextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from steward_datos.contexto import fijar_en_bd
from steward_datos.contratos import ContextoUsuario
from steward_datos.db.sesion import sesion

pytestmark = [pytest.mark.bd, pytest.mark.usefixtures("base_lista")]

ANA = ContextoUsuario(usuario_id="dev-ana", rol="analista")
NADIE = ContextoUsuario(usuario_id="sin-entidades", rol="analista")
ADMIN = ContextoUsuario(usuario_id="admin-pruebas", rol="administrador")

TABLAS_POR_CASO = {
    "casos": "id", "documentos": "caso_id", "facturas": "caso_id", "conceptos_factura": "caso_id",
    "campos_extraidos": "caso_id", "hallazgos": "caso_id", "bitacora": "caso_id", "pagos": "caso_id",
}
TABLAS_POR_ENTIDAD = ["ordenes_compra", "centros_costo", "clientes"]


@pytest.fixture(scope="module", autouse=True)
def rol_mcp_disponible(base_lista):
    with sesion() as s:
        if not s.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'steward_mcp'")).scalar():
            pytest.skip("El rol steward_mcp no existe en este servidor (lo crea db/roles/01_roles.sql)")


@contextmanager
def como_mcp(usuario=None):
    """Transacción con el rol del servidor MCP y, si se da, el contexto del usuario."""
    with sesion() as s:
        s.execute(text("SET LOCAL ROLE steward_mcp"))
        if usuario is not None:
            fijar_en_bd(s, usuario)
        yield s
        s.rollback()


def casos_visibles(usuario):
    with como_mcp(usuario) as s:
        return set(s.execute(text("SELECT caso_id FROM v_casos")).scalars())


@pytest.mark.parametrize("tabla,columna", TABLAS_POR_CASO.items())
def test_tabla_base_solo_muestra_casos_visibles(tabla, columna):
    permitidos = casos_visibles(ANA)
    with como_mcp(ANA) as s:
        vistos = set(s.execute(text(f"SELECT DISTINCT {columna} FROM {tabla}")).scalars())
    assert vistos <= permitidos


@pytest.mark.parametrize("tabla", TABLAS_POR_ENTIDAD)
def test_tabla_base_solo_muestra_entidades_visibles(tabla):
    with como_mcp(ANA) as s:
        permitidas = set(s.execute(text("SELECT rfc FROM v_entidades_visibles")).scalars())
        vistas = set(s.execute(text(f"SELECT DISTINCT entidad_rfc FROM {tabla}")).scalars())
    assert permitidas
    assert vistas <= permitidas


def test_analista_no_ve_casos_de_otras_entidades():
    de_ana = casos_visibles(ANA)
    todos = casos_visibles(ADMIN)
    assert de_ana and todos - de_ana, "La semilla debe tener casos fuera de las entidades de dev-ana"
    ajeno = sorted(todos - de_ana)[0]
    with como_mcp(ANA) as s:
        assert s.execute(text("SELECT count(*) FROM casos WHERE id = :id"), {"id": ajeno}).scalar() == 0
        assert s.execute(text("SELECT count(*) FROM bitacora WHERE caso_id = :id"), {"id": ajeno}).scalar() == 0
    with como_mcp(ADMIN) as s:
        assert s.execute(text("SELECT count(*) FROM casos WHERE id = :id"), {"id": ajeno}).scalar() == 1


@pytest.mark.parametrize("usuario", [None, NADIE], ids=["sin-contexto", "sin-entidades"])
def test_sin_contexto_o_sin_entidades_no_hay_filas(usuario):
    with como_mcp(usuario) as s:
        for tabla in ["casos", "facturas", "bitacora", "clientes"]:
            assert s.execute(text(f"SELECT count(*) FROM {tabla}")).scalar() == 0, tabla


def test_bitacora_sin_caso_es_invisible_para_analista():
    with como_mcp(ANA) as s:
        assert s.execute(text("SELECT count(*) FROM bitacora WHERE caso_id IS NULL")).scalar() == 0


@pytest.mark.parametrize("tabla", ["conversaciones", "mensajes", "usuarios_entidades"])
def test_mcp_no_lee_conversaciones_ni_asignaciones(tabla):
    with pytest.raises(DBAPIError):
        with como_mcp(ADMIN) as s:
            s.execute(text(f"SELECT 1 FROM {tabla} LIMIT 1"))


def test_tools_reales_funcionan_con_el_rol_del_mcp():
    """Las tools que leen tablas base (detalle del caso, bitácora) siguen funcionando bajo RLS con contexto."""
    from steward_datos.contratos import ConsultarBitacoraEntrada
    from steward_datos.tools.consultar_bitacora import consultar_bitacora
    from steward_datos.tools.consultas_chat import consultar_caso as detalle_caso

    permitido = sorted(casos_visibles(ANA))[0]
    ajeno = sorted(casos_visibles(ADMIN) - casos_visibles(ANA))[0]
    with como_mcp(ANA) as s:
        assert detalle_caso(permitido, s).id == permitido
        with pytest.raises(ValueError):
            detalle_caso(ajeno, s)  # bajo RLS el caso ajeno simplemente no existe
        eventos = consultar_bitacora(ConsultarBitacoraEntrada(limite=200), usuario=ANA, s=s).eventos
        assert {e.caso_id for e in eventos} <= casos_visibles(ANA)


def test_backend_lee_las_tablas_base_sin_restriccion():
    """La política solo restringe al MCP. Los demás usuarios necesitan poder ejecutar las funciones de la política
    aunque no las evalúen (migración 0006): antes de ella, el backend recibía "permission denied".
    Se prueba con steward_backend porque sus permisos vienen de las migraciones; los de steward_carga los da
    db/roles/03_permisos.sql, que no corre en la base de pruebas."""
    rol = "steward_backend"
    with sesion() as s:
        if not s.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": rol}).scalar():
            pytest.skip(f"El rol {rol} no existe en este servidor")
        total = {t: s.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in [*TABLAS_POR_CASO, *TABLAS_POR_ENTIDAD]}
    with sesion() as s:
        s.execute(text(f"SET LOCAL ROLE {rol}"))
        for tabla in [*TABLAS_POR_CASO, *TABLAS_POR_ENTIDAD]:
            assert s.execute(text(f"SELECT count(*) FROM {tabla}")).scalar() == total[tabla], tabla
        s.rollback()


def test_backend_consulta_las_vistas_con_contexto():
    with sesion() as s:
        if not s.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'steward_backend'")).scalar():
            pytest.skip("El rol steward_backend no existe en este servidor")
    with sesion() as s:
        s.execute(text("SET LOCAL ROLE steward_backend"))
        fijar_en_bd(s, ANA)
        assert s.execute(text("SELECT count(*) FROM v_casos")).scalar() > 0
        # La misma forma que usa GET /api/bitacora para un analista.
        s.execute(text("SELECT count(*) FROM bitacora WHERE caso_id IN (SELECT caso_id FROM v_casos)")).scalar()
        s.rollback()


def test_politicas_siguen_siendo_globales():
    with como_mcp(NADIE) as s:
        assert s.execute(text("SELECT count(*) FROM politica_fragmentos")).scalar() > 0
