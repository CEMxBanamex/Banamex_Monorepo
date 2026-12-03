"""Solicitudes de acceso por HTTP con PostgreSQL real. Cognito se reemplaza por un doble para ver qué se le pide."""
from contextlib import contextmanager
import os
import unittest
from unittest.mock import MagicMock, patch
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from steward_datos.db.models import EventoBitacora, SolicitudAcceso, UsuarioEntidad

from backend.api import accesos, autenticacion
from backend.api.cognito_admin import ErrorCognito
from backend.api.main import app

BD_PRUEBAS = os.getenv("DATABASE_URL_PRUEBAS")
ADMIN = {"X-Usuario": "admin-pruebas", "X-Rol": "administrador"}
ANALISTA = {"X-Usuario": "dev-ana", "X-Rol": "analista"}


@unittest.skipUnless(BD_PRUEBAS, "Requiere PostgreSQL de pruebas migrado y con semillas")
class TestSolicitudesDeAcceso(unittest.TestCase):
    def setUp(self):
        self.motor = create_engine(BD_PRUEBAS)
        self.addCleanup(self.motor.dispose)

        @contextmanager
        def abrir():
            with Session(self.motor, expire_on_commit=False) as s, s.begin():
                yield s

        self.abrir = abrir
        self.cognito = MagicMock()
        for parche in (
            patch.dict(os.environ, {"AUTH_MODE": "dev"}),
            patch.object(accesos, "sesion", abrir),
            patch.object(autenticacion, "sesion", abrir),
            patch.object(accesos, "administrador_cuentas", return_value=self.cognito),
        ):
            parche.start()
            self.addCleanup(parche.stop)
        self.cliente = TestClient(app)

    def _nuevo(self):
        uid = f"dev-nuevo-{uuid.uuid4().hex[:8]}"
        return uid, {"X-Usuario": uid}

    def _solicitar(self, cabeceras, area="Cuentas por pagar"):
        return self.cliente.post("/api/solicitudes", headers=cabeceras, json={"area": area, "nombre": "Persona Nueva"})

    def test_flujo_solicitar_y_aprobar(self):
        uid, sin_rol = self._nuevo()

        me = self.cliente.get("/api/me", headers=sin_rol)
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["estado"], "sin_solicitud")

        # Sin rol no hay acceso a los endpoints de negocio.
        self.assertEqual(self.cliente.get("/api/casos", headers=sin_rol).status_code, 401)

        creada = self._solicitar(sin_rol)
        self.assertEqual(creada.status_code, 201, creada.text)
        self.assertEqual(creada.json()["estado"], "pendiente")
        self.assertEqual(self._solicitar(sin_rol, area="Tesorería").json()["area"], "Tesorería")

        # Solo el administrador ve y decide.
        self.assertEqual(self.cliente.get("/api/admin/solicitudes", headers=ANALISTA).status_code, 403)
        pendientes = self.cliente.get("/api/admin/solicitudes", headers=ADMIN)
        self.assertEqual(pendientes.status_code, 200, pendientes.text)
        self.assertIn(uid, {x["usuario_id"] for x in pendientes.json()["solicitudes"]})
        self.assertGreaterEqual(pendientes.json()["conteos"]["pendiente"], 1)

        entidades = self.cliente.get("/api/admin/entidades", headers=ADMIN).json()
        rfc = entidades[0]["rfc"]
        ruta = f"/api/admin/solicitudes/{uid}/aprobar"
        self.assertEqual(self.cliente.post(ruta, headers=ADMIN, json={"rol": "analista"}).status_code, 422)
        self.assertEqual(self.cliente.post(ruta, headers=ADMIN, json={"entidades": ["XXX000000XX0"]}).status_code, 422)
        self.cognito.aprobar.assert_not_called()

        aprobada = self.cliente.post(ruta, headers=ADMIN, json={"rol": "analista", "entidades": [rfc.lower()]})
        self.assertEqual(aprobada.status_code, 200, aprobada.text)
        self.assertEqual(aprobada.json()["estado"], "aprobada")
        self.assertEqual(aprobada.json()["entidades"], [rfc])
        self.cognito.aprobar.assert_called_once_with(uid, "analista")
        self.assertEqual(self.cliente.post(ruta, headers=ADMIN, json={"entidades": [rfc]}).status_code, 409)

        with self.abrir() as s:
            self.assertEqual(list(s.scalars(select(UsuarioEntidad.entidad_rfc).where(UsuarioEntidad.usuario_id == uid))),
                             [rfc])
            self.assertEqual(s.get(SolicitudAcceso, uid).revisado_por, "admin-pruebas")
            acciones = set(s.scalars(select(EventoBitacora.accion).where(
                EventoBitacora.datos["usuario_id"].astext == uid)))
        self.assertEqual(acciones, {"acceso_solicitado", "acceso_aprobado"})

        # Ya aprobado (en dev el rol llega en X-Rol) ve su estado y ya no puede volver a solicitar.
        con_rol = {"X-Usuario": uid, "X-Rol": "analista"}
        self.assertEqual(self.cliente.get("/api/me", headers=con_rol).json()["estado"], "aprobada")
        self.assertEqual(self._solicitar(con_rol).status_code, 409)

    def test_si_cognito_falla_la_solicitud_sigue_pendiente(self):
        uid, sin_rol = self._nuevo()
        self.assertEqual(self._solicitar(sin_rol).status_code, 201)
        rfc = self.cliente.get("/api/admin/entidades", headers=ADMIN).json()[0]["rfc"]
        self.cognito.aprobar.side_effect = ErrorCognito("caído")

        respuesta = self.cliente.post(f"/api/admin/solicitudes/{uid}/aprobar", headers=ADMIN, json={"entidades": [rfc]})

        self.assertEqual(respuesta.status_code, 502)
        with self.abrir() as s:
            self.assertEqual(s.get(SolicitudAcceso, uid).estado, "pendiente")
            self.assertIsNone(s.scalar(select(UsuarioEntidad.entidad_rfc).where(UsuarioEntidad.usuario_id == uid)))

    def test_rechazar_y_revocar(self):
        uid, sin_rol = self._nuevo()
        self.assertEqual(self._solicitar(sin_rol).status_code, 201)
        ruta = f"/api/admin/solicitudes/{uid}/rechazar"

        self.assertEqual(self.cliente.post(ruta, headers=ADMIN, json={"motivo": ""}).status_code, 422)
        rechazada = self.cliente.post(ruta, headers=ADMIN, json={"motivo": "No pertenece al equipo del piloto"})
        self.assertEqual(rechazada.status_code, 200, rechazada.text)
        self.cognito.revocar.assert_called_once_with(uid)

        me = self.cliente.get("/api/me", headers=sin_rol).json()
        self.assertEqual(me["estado"], "rechazada")
        self.assertEqual(me["motivo"], "No pertenece al equipo del piloto")
        self.assertEqual(self._solicitar(sin_rol).status_code, 409)
        self.assertEqual(self.cliente.post(ruta, headers=ADMIN, json={"motivo": "otra vez"}).status_code, 409)

    def test_admin_no_se_revoca_a_si_mismo(self):
        respuesta = self.cliente.post("/api/admin/solicitudes/admin-pruebas/rechazar", headers=ADMIN,
                                      json={"motivo": "prueba"})
        self.assertEqual(respuesta.status_code, 409)


if __name__ == "__main__":
    unittest.main()
