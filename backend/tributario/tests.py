from unittest.mock import MagicMock, patch
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from .serializers import AdminUserSerializer, SerializerCalificacion
from .views import _generar_token_jwt, _verificar_password


def _auth_header(username="wil", rol="Corredor", sub="u1"):
    token = _generar_token_jwt(sub, username, rol)
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@override_settings(
    SECRET_KEY="clave-de-prueba-segura-dj1948-2026-32ch!",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
class ModuloDJ1948UnitTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_cp01_hash_y_verificacion_password_usuario(self):
        """CP-01: Verifica que AdminUserSerializer hashee la clave y _verificar_password la valide."""
        with patch.object(AdminUserSerializer, "validate_username", side_effect=lambda v: v.strip()):
            serializer = AdminUserSerializer(data={
                "username": "jperez",
                "nombre": "Juan Perez",
                "email": "jperez@nuam.cl",
                "password": "ClaveSegura123",
                "role": "Corredor",
            })
            self.assertTrue(serializer.is_valid(), serializer.errors)

            with patch("django.db.models.Model.save", create=True), \
                 patch.object(AdminUserSerializer, "create", wraps=serializer.create):
                with patch("mongoengine.Document.save"):
                    usuario = serializer.save()

            self.assertNotEqual(usuario.password, "ClaveSegura123")
            self.assertTrue(usuario.password.startswith("pbkdf2_"))
            self.assertTrue(_verificar_password("ClaveSegura123", usuario.password))
            self.assertFalse(_verificar_password("ClaveIncorrecta", usuario.password))

    def test_cp02_regla_suma_factores_8_a_16_limite_normativo(self):
        """CP-02 (Borde): Suma de factores 8 al 16 <= 1.0 pasa; > 1.0 rechaza."""
        with patch.object(SerializerCalificacion, "validate", wraps=SerializerCalificacion().validate), \
             patch("mongoengine.queryset.manager.QuerySetManager.__get__") as mock_qs:
            mock_qs.return_value.return_value.first.return_value = None

            valido = SerializerCalificacion(data={
                "ejercicio": 2026,
                "instrumento": "ACCION_CHILE",
                "secuencia_evento": 10001,
                "factores": {"factor_08": 0.50, "factor_12": 0.30, "factor_16": 0.20},
            })
            self.assertTrue(valido.is_valid(), valido.errors)

            invalido = SerializerCalificacion(data={
                "ejercicio": 2026,
                "instrumento": "ACCION_CHILE",
                "secuencia_evento": 10002,
                "factores": {"factor_08": 0.70, "factor_10": 0.40},
            })
            self.assertFalse(invalido.is_valid())
            self.assertIn("non_field_errors", invalido.errors)

    def test_cp03_login_bloqueo_fuerza_bruta_tras_3_intentos(self):
        """CP-03 (Borde/Seguridad): 3 intentos fallidos bloquean la cuenta con HTTP 429."""
        with patch("mongoengine.queryset.manager.QuerySetManager.__get__") as mock_qs:
            mock_qs.return_value.return_value.first.return_value = None

            for _ in range(2):
                res = self.client.post(
                    "/api/login/",
                    {"username": "wil", "password": "incorrecta"},
                    format="json",
                )
                self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

            res_bloqueo = self.client.post(
                "/api/login/",
                {"username": "wil", "password": "incorrecta"},
                format="json",
            )
            self.assertEqual(res_bloqueo.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertTrue(res_bloqueo.data.get("bloqueado"))

    def test_cp04_logout_revoca_token_jwt_en_blacklist(self):
        """CP-04 (Seguridad): Tras POST /api/logout/, el token JWT queda revocado (HTTP 401)."""
        token = _generar_token_jwt("u1", "wil", "Corredor")
        auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

        res_logout = self.client.post("/api/logout/", **auth)
        self.assertEqual(res_logout.status_code, status.HTTP_200_OK)

        res_reuso = self.client.get("/api/calificaciones/", **auth)
        self.assertEqual(res_reuso.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_cp05_rbac_auditor_solo_lectura_y_sin_acceso_admin(self):
        """CP-05 (Seguridad RBAC): Auditor no puede crear calificaciones ni listar usuarios (HTTP 403)."""
        headers_auditor = _auth_header("nico", "Auditor", "u2")

        res_calif = self.client.post(
            "/api/calificaciones/",
            {"ejercicio": 2026, "instrumento": "TEST_AUD", "secuencia_evento": 1},
            format="json",
            **headers_auditor,
        )
        self.assertEqual(res_calif.status_code, status.HTTP_403_FORBIDDEN)

        res_users = self.client.get("/api/usuarios/", **headers_auditor)
        self.assertEqual(res_users.status_code, status.HTTP_403_FORBIDDEN)

    def test_cp06_carga_masiva_errores_parciales_retorna_207(self):
        """CP-06 (Estrés/Lote): Lote CSV con filas válidas e inválidas retorna 207 Multi-Status."""
        headers_corredor = _auth_header("wil", "Corredor", "u1")
        lote = [
            {
                "ejercicio": 2026,
                "instrumento": "INSTRUMENTO_OK",
                "secuencia_evento": 10010,
                "factores": {"factor_08": 0.45},
            },
            {
                "ejercicio": 1995,  # Fuera de rango 2000-2026
                "instrumento": "INSTRUMENTO_ERR",
                "secuencia_evento": 10011,
            },
        ]

        mock_guardado = MagicMock(id="obj_ok_1")
        with patch("mongoengine.queryset.manager.QuerySetManager.__get__") as mock_qs, \
             patch("mongoengine.Document.save", return_value=mock_guardado):
            mock_qs.return_value.return_value.first.return_value = None

            res = self.client.post(
                "/api/calificaciones/",
                lote,
                format="json",
                **headers_corredor,
            )
            self.assertEqual(res.status_code, status.HTTP_207_MULTI_STATUS)
            self.assertEqual(res.data["guardados_count"], 1)
            self.assertEqual(res.data["rechazados_count"], 1)