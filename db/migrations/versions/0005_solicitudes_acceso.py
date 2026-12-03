"""solicitudes de acceso al MVP

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-02 22:00:00

Con el auto-registro de Cognito, cualquiera crea su cuenta y verifica su correo, pero entra sin grupo. Esta tabla es
el registro auditable de esas solicitudes: quién pidió acceso, con qué datos, quién decidió, cuándo y por qué.
Cognito sigue siendo la fuente del rol (grupo); la tabla permite además cortar el acceso de inmediato al rechazar,
sin esperar a que caduque el token.

La bitácora gana tres acciones para registrar el ciclo de cada solicitud.
"""
import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

ACCIONES_ANTES = ("caso_creado", "extraccion", "politicas_consultadas", "regla_aplicada", "resultado_sugerido",
                  "correccion", "comentario", "confirmacion", "escalamiento", "error", "politica_cargada")
ACCIONES_NUEVAS = ("acceso_solicitado", "acceso_aprobado", "acceso_rechazado")


def _check(acciones):
    return "accion IN (" + ", ".join(f"'{a}'" for a in acciones) + ")"


def upgrade():
    op.create_table(
        'solicitudes_acceso',
        sa.Column('usuario_id', sa.Text(), primary_key=True),  # sub de Cognito (o X-Usuario en dev)
        sa.Column('correo', sa.Text(), nullable=False),
        sa.Column('nombre', sa.Text(), nullable=False),
        sa.Column('area', sa.Text()),
        sa.Column('estado', sa.String(10), nullable=False, server_default='pendiente'),
        sa.Column('rol', sa.String(13), nullable=False, server_default='analista'),
        sa.Column('motivo', sa.Text()),
        sa.Column('revisado_por', sa.Text()),
        sa.Column('revisado_en', sa.DateTime(timezone=True)),
        sa.Column('creada_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('actualizada_en', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("estado IN ('pendiente', 'aprobada', 'rechazada')", name='ck_solicitudes_estado'),
        sa.CheckConstraint("rol IN ('analista', 'administrador')", name='ck_solicitudes_rol'),
        sa.CheckConstraint("estado <> 'rechazada' OR coalesce(trim(motivo), '') <> ''",
                           name='ck_solicitudes_motivo_rechazo'),
    )
    op.create_index('ix_solicitudes_estado', 'solicitudes_acceso', ['estado', 'creada_en'])
    op.create_index('uq_solicitudes_correo', 'solicitudes_acceso', [sa.text('lower(correo)')], unique=True)

    op.drop_constraint('ck_bitacora_accion', 'bitacora', type_='check')
    op.create_check_constraint('ck_bitacora_accion', 'bitacora', _check(ACCIONES_ANTES + ACCIONES_NUEVAS))

    # Solo el backend administra solicitudes. El MCP y el usuario de consultas no las ven.
    op.execute("""
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'steward_backend') THEN
    GRANT SELECT, INSERT, UPDATE ON solicitudes_acceso TO steward_backend;
  END IF;
END $$;
""")


def downgrade():
    # La bitácora es de solo inserción (un trigger bloquea DELETE): los eventos de acceso ya registrados se quedan y
    # la restricción anterior vuelve como NOT VALID, que solo aplica a las filas nuevas.
    op.drop_constraint('ck_bitacora_accion', 'bitacora', type_='check')
    op.execute(f"ALTER TABLE bitacora ADD CONSTRAINT ck_bitacora_accion CHECK ({_check(ACCIONES_ANTES)}) NOT VALID")
    op.drop_table('solicitudes_acceso')
