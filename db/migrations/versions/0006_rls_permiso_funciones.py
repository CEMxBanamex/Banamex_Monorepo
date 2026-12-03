"""permiso de ejecución de las funciones de la seguridad por fila

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-03 12:00:00

La migración 0004 quitó a PUBLIC el permiso de ejecutar app_caso_visible y app_entidad_visible, y se lo dio solo a
steward_mcp. Pero PostgreSQL exige permiso de ejecución sobre toda función que aparezca en una política de RLS a
cualquier usuario que consulte la tabla, aunque la condición no llegue a evaluarla
(`current_user <> 'steward_mcp' OR app_caso_visible(...)`). Resultado: el backend recibía "permission denied for
function app_caso_visible" en /api/casos y /api/bitacora.

Se devuelve el permiso a PUBLIC. Es seguro: las funciones solo responden si un caso o una entidad es visible con el
contexto (app.rol, app.usuario) de la propia sesión, lo mismo que ya puede consultar quien lee v_casos.
"""
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("GRANT EXECUTE ON FUNCTION app_caso_visible(text), app_entidad_visible(text) TO PUBLIC")


def downgrade():
    op.execute("REVOKE EXECUTE ON FUNCTION app_caso_visible(text), app_entidad_visible(text) FROM PUBLIC")
