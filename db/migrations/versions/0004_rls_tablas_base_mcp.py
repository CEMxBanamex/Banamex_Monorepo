"""seguridad por fila en las tablas base para el usuario del MCP

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-02 12:00:00

Hasta ahora el aislamiento por usuario vivía solo en las vistas v_*: steward_mcp tiene SELECT sobre todas las
tablas (migración 0002), así que una tool que consultara `facturas` en lugar de `v_facturas` se saltaba la
seguridad por fila sin que nada lo impidiera.

Esta migración hace que la base lo imponga:
- Row Level Security en las tablas de negocio. Para steward_mcp, una fila solo es visible si su caso aparece en
  v_casos (o su entidad en v_entidades_visibles) con el contexto de la transacción (SET LOCAL app.rol / app.usuario).
  Sin contexto no devuelve filas.
- El resto de los usuarios (backend, carga, equipo) no cambia: la política los deja pasar. Las vistas corren con los
  permisos de su dueño, que no está sujeto a RLS (no se usa FORCE), así que siguen filtrando igual que antes.
- steward_mcp deja de poder leer conversaciones, mensajes y usuarios_entidades: ninguna tool las necesita.

La regla de visibilidad sigue siendo una sola: v_casos y v_entidades_visibles (migración 0002).
"""
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

# Tablas cuya visibilidad depende del caso, con la columna que lo identifica.
POR_CASO = {
    "casos": "id",
    "documentos": "caso_id",
    "facturas": "caso_id",
    "conceptos_factura": "caso_id",
    "campos_extraidos": "caso_id",
    "hallazgos": "caso_id",
    "bitacora": "caso_id",
    "pagos": "caso_id",
}
# Tablas cuya visibilidad depende de la entidad receptora.
POR_ENTIDAD = {
    "ordenes_compra": "entidad_rfc",
    "centros_costo": "entidad_rfc",
    "clientes": "entidad_rfc",
}
SIN_ACCESO_MCP = ["conversaciones", "mensajes", "usuarios_entidades"]

POLITICA = "aislamiento_mcp"


def upgrade():
    # SECURITY DEFINER: corren como el dueño de las vistas, sin RLS de por medio, pero leen el contexto
    # (app.rol, app.usuario) de la sesión que llama. search_path fijo para que nadie las desvíe.
    op.execute("""
CREATE FUNCTION app_caso_visible(p_caso_id text) RETURNS boolean
  LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS
  $$ SELECT p_caso_id IS NOT NULL AND EXISTS (SELECT 1 FROM v_casos WHERE caso_id = p_caso_id) $$;

CREATE FUNCTION app_entidad_visible(p_rfc text) RETURNS boolean
  LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS
  $$ SELECT p_rfc IS NOT NULL AND EXISTS (SELECT 1 FROM v_entidades_visibles WHERE rfc = p_rfc) $$;

REVOKE EXECUTE ON FUNCTION app_caso_visible(text), app_entidad_visible(text) FROM PUBLIC;
""")
    for tabla, columna in {**POR_CASO, **POR_ENTIDAD}.items():
        funcion = "app_caso_visible" if tabla in POR_CASO else "app_entidad_visible"
        op.execute(f"""
ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY;
CREATE POLICY {POLITICA} ON {tabla}
  USING (current_user <> 'steward_mcp' OR {funcion}({columna}));
""")
    tablas = ", ".join(SIN_ACCESO_MCP)
    op.execute(f"""
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'steward_mcp') THEN
    GRANT EXECUTE ON FUNCTION app_caso_visible(text), app_entidad_visible(text) TO steward_mcp;
    REVOKE SELECT ON {tablas} FROM steward_mcp;
  END IF;
END $$;
""")


def downgrade():
    tablas = ", ".join(SIN_ACCESO_MCP)
    op.execute(f"""
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'steward_mcp') THEN
    GRANT SELECT ON {tablas} TO steward_mcp;
  END IF;
END $$;
""")
    for tabla in {**POR_CASO, **POR_ENTIDAD}:
        op.execute(f"DROP POLICY IF EXISTS {POLITICA} ON {tabla}; ALTER TABLE {tabla} DISABLE ROW LEVEL SECURITY;")
    op.execute("DROP FUNCTION IF EXISTS app_caso_visible(text), app_entidad_visible(text);")
