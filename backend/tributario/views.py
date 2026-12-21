import datetime
import hashlib
import os
import re
import uuid
import jwt

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone
from mongoengine.errors import DoesNotExist, ValidationError
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    CalificacionTributaria,
    MovimientoAuditoria,
    SesionUsuario,
    TokenBlacklist,
    UsuarioMongo,
    blacklist_token,
    build_access_payload,
    is_token_blacklisted,
)

# ---------------------------------------------------------------------------
# Helpers JWT y Sesiones
# ---------------------------------------------------------------------------

ACCESS_TTL_SECONDS = int(os.getenv("JWT_ACCESS_TTL_SECONDS", "900"))
REFRESH_TTL_SECONDS = int(os.getenv("JWT_REFRESH_TTL_SECONDS", "604800"))
REFRESH_COOKIE_NAME = "nuam_refresh_token"


def _jwt_secret() -> str:
    return getattr(settings, "JWT_SECRET_KEY", settings.SECRET_KEY)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _build_payload(usuario: UsuarioMongo, token_type: str, ttl_seconds: int, jti: str | None = None) -> dict:
    now = datetime.datetime.now(datetime.timezone.utc)
    if token_type == "access" and jti is None:
        base = build_access_payload(usuario.username, usuario.role, ttl_seconds=ttl_seconds)
        base["sub"] = str(usuario.id)
        base["rol"] = usuario.role
        return base

    return {
        "sub": str(usuario.id),
        "username": usuario.username,
        "role": usuario.role,
        "rol": usuario.role,
        "type": token_type,
        "jti": jti or str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + datetime.timedelta(seconds=ttl_seconds)).timestamp()),
    }


def encode_jwt(payload: dict) -> str:
    token = jwt.encode(payload, _jwt_secret(), algorithm="HS256")
    return token.decode("utf-8") if isinstance(token, bytes) else token


def decode_jwt(raw_token: str, verify_exp: bool = True) -> dict:
    return jwt.decode(
        raw_token,
        _jwt_secret(),
        algorithms=["HS256"],
        options={"verify_exp": verify_exp},
    )


def _extract_bearer_token(request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    return token or None


def _verificar_password(usuario: UsuarioMongo, raw_password: str) -> bool:
    stored = usuario.password or ""
    if stored.startswith(("pbkdf2_", "argon2$", "bcrypt$", "scrypt$")):
        return check_password(raw_password, stored)
    return _sha256(raw_password) == stored or raw_password == stored


def _registrar_auditoria(usuario_username: str, accion: str, detalle: str, rol: str = "Desconocido") -> None:
    try:
        MovimientoAuditoria(
            fecha=timezone.now(),
            usuario=usuario_username or "anonimo",
            rol=rol or "Desconocido",
            accion=accion,
            detalle=detalle,
        ).save()
    except Exception:
        pass


def _client_meta(request) -> tuple[str, str]:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "")
    ua = (request.headers.get("User-Agent") or "")[:300]
    return ip, ua


# ---------------------------------------------------------------------------
# Autenticación DRF con verificación de Blacklist
# ---------------------------------------------------------------------------

class BlacklistedJWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        raw_token = _extract_bearer_token(request)
        if not raw_token:
            return None

        try:
            payload = decode_jwt(raw_token, verify_exp=True)
        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed("Token expirado.")
        except jwt.InvalidTokenError:
            raise AuthenticationFailed("Token inválido.")

        if payload.get("type") not in (None, "access"):
            raise AuthenticationFailed("Tipo de token no válido para este recurso.")

        if is_token_blacklisted(payload, raw_token):
            raise AuthenticationFailed("Token revocado. Inicie sesión nuevamente.")

        user_id = payload.get("sub")
        username = payload.get("username")
        usuario = None
        try:
            if user_id:
                usuario = UsuarioMongo.objects(id=user_id).first()
            if usuario is None and username:
                usuario = UsuarioMongo.objects(username=username).first()
        except Exception:
            usuario = None

        if usuario is None or not getattr(usuario, "is_active", True):
            raise AuthenticationFailed("Usuario inactivo o inexistente.")

        request.jwt_payload = payload
        request.jwt_raw_token = raw_token
        return (usuario, payload)


def _tiene_rol(request, roles_permitidos: set[str]) -> bool:
    usuario = getattr(request, "user", None)
    rol = getattr(usuario, "role", None)
    return bool(rol and rol in roles_permitidos)


# ---------------------------------------------------------------------------
# Autenticación: Login, Refresh, Logout
# ---------------------------------------------------------------------------

class LoginApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""

        if not username or not password:
            return Response(
                {"error": "Debe indicar username y password."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        usuario = UsuarioMongo.objects(username=username).first()
        if usuario is None or not _verificar_password(usuario, password):
            _registrar_auditoria(username, "LOGIN_FALLIDO", "Credenciales inválidas.")
            return Response(
                {"error": "Credenciales inválidas."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not getattr(usuario, "is_active", True):
            _registrar_auditoria(username, "LOGIN_BLOQUEADO", "Usuario inactivo.", rol=usuario.role)
            return Response(
                {"error": "Usuario deshabilitado."},
                status=status.HTTP_403_FORBIDDEN,
            )

        session_jti = str(uuid.uuid4())
        access_payload = _build_payload(usuario, "access", ACCESS_TTL_SECONDS)
        refresh_payload = _build_payload(usuario, "refresh", REFRESH_TTL_SECONDS, jti=session_jti)

        access_token = encode_jwt(access_payload)
        refresh_token = encode_jwt(refresh_payload)

        ip, ua = _client_meta(request)
        expira_en = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=REFRESH_TTL_SECONDS)
        SesionUsuario(
            usuario_id=str(usuario.id),
            username=usuario.username,
            rol=usuario.role,
            jti=session_jti,
            refresh_token_hash=_sha256(refresh_token),
            user_agent=ua,
            ip_address=ip,
            revocada=False,
            expira_en=expira_en,
        ).save()

        _registrar_auditoria(usuario.username, "LOGIN_OK", "Inicio de sesión exitoso.", rol=usuario.role)

        response = Response(
            {
                "access_token": access_token,
                "token": access_token,
                "token_type": "Bearer",
                "expires_in": ACCESS_TTL_SECONDS,
                "usuario": {
                    "id": str(usuario.id),
                    "username": usuario.username,
                    "role": usuario.role,
                },
            },
            status=status.HTTP_200_OK,
        )

        response.set_cookie(
            key=REFRESH_COOKIE_NAME,
            value=refresh_token,
            max_age=REFRESH_TTL_SECONDS,
            httponly=True,
            secure=not settings.DEBUG,
            samesite="Lax",
            path="/",
        )
        return response


class RefreshTokenApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw_refresh = request.COOKIES.get(REFRESH_COOKIE_NAME) or request.data.get("refresh_token")
        if not raw_refresh:
            return Response(
                {"error": "No se encontró cookie de refresh token."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            payload = decode_jwt(raw_refresh, verify_exp=True)
        except jwt.ExpiredSignatureError:
            return Response({"error": "Refresh token expirado."}, status=status.HTTP_401_UNAUTHORIZED)
        except jwt.InvalidTokenError:
            return Response({"error": "Refresh token inválido."}, status=status.HTTP_401_UNAUTHORIZED)

        if payload.get("type") != "refresh":
            return Response({"error": "Token no corresponde a refresh."}, status=status.HTTP_401_UNAUTHORIZED)

        if is_token_blacklisted(payload, raw_refresh):
            return Response({"error": "Refresh token revocado."}, status=status.HTTP_401_UNAUTHORIZED)

        jti = payload.get("jti")
        sesion = SesionUsuario.objects(jti=jti).first() if jti else None
        if sesion is None or sesion.revocada or sesion.refresh_token_hash != _sha256(raw_refresh):
            return Response({"error": "Sesión revocada o inválida."}, status=status.HTTP_401_UNAUTHORIZED)

        usuario = UsuarioMongo.objects(id=payload.get("sub")).first()
        if usuario is None or not getattr(usuario, "is_active", True):
            return Response({"error": "Usuario no válido."}, status=status.HTTP_401_UNAUTHORIZED)

        # Revocar sesión anterior y blacklist del refresh usado
        sesion.revocada = True
        sesion.ultimo_uso_en = timezone.now()
        sesion.save()
        blacklist_token(raw_refresh, token_type="refresh", username=usuario.username)

        new_jti = str(uuid.uuid4())
        new_access_payload = _build_payload(usuario, "access", ACCESS_TTL_SECONDS)
        new_refresh_payload = _build_payload(usuario, "refresh", REFRESH_TTL_SECONDS, jti=new_jti)

        new_access = encode_jwt(new_access_payload)
        new_refresh = encode_jwt(new_refresh_payload)

        ip, ua = _client_meta(request)
        SesionUsuario(
            usuario_id=str(usuario.id),
            username=usuario.username,
            rol=usuario.role,
            jti=new_jti,
            refresh_token_hash=_sha256(new_refresh),
            user_agent=ua,
            ip_address=ip,
            revocada=False,
            expira_en=datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=REFRESH_TTL_SECONDS),
        ).save()

        response = Response(
            {
                "access_token": new_access,
                "token": new_access,
                "token_type": "Bearer",
                "expires_in": ACCESS_TTL_SECONDS,
            },
            status=status.HTTP_200_OK,
        )
        response.set_cookie(
            key=REFRESH_COOKIE_NAME,
            value=new_refresh,
            max_age=REFRESH_TTL_SECONDS,
            httponly=True,
            secure=not settings.DEBUG,
            samesite="Lax",
            path="/",
        )
        return response


class LogoutApiView(APIView):
    authentication_classes = [BlacklistedJWTAuthentication]

    def post(self, request):
        username = getattr(request.user, "username", "")
        rol = getattr(request.user, "role", "Desconocido")

        access_token = getattr(request, "jwt_raw_token", None) or _extract_bearer_token(request)
        if access_token:
            blacklist_token(access_token, token_type="access", username=username)

        refresh_cookie = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if refresh_cookie:
            blacklist_token(refresh_cookie, token_type="refresh", username=username)
            try:
                r_payload = decode_jwt(refresh_cookie, verify_exp=False)
                r_jti = r_payload.get("jti")
                if r_jti:
                    SesionUsuario.objects(jti=r_jti).update_one(set__revocada=True)
            except jwt.InvalidTokenError:
                pass

        _registrar_auditoria(username, "LOGOUT", "Sesión cerrada y tokens revocados.", rol=rol)

        response = Response({"mensaje": "Sesión cerrada correctamente."}, status=status.HTTP_200_OK)
        response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
        return response


# ---------------------------------------------------------------------------
# Calificaciones Tributarias DJ1948 (Individual + Carga Masiva 207)
# ---------------------------------------------------------------------------

def _validar_y_construir_calificacion(item: dict):
    errores = {}
    ejercicio = item.get("ejercicio")
    instrumento = (item.get("instrumento") or "").strip()
    secuencia = item.get("secuencia_evento")
    factores = item.get("factores")

    if not isinstance(ejercicio, int) or ejercicio < 1900 or ejercicio > 2100:
        errores["ejercicio"] = "Debe ser un año entero válido."
    if not instrumento:
        errores["instrumento"] = "Campo obligatorio."
    if not isinstance(secuencia, int) or secuencia < 1:
        errores["secuencia_evento"] = "Debe ser entero positivo."
    if not isinstance(factores, dict) or not factores:
        errores["factores"] = "Debe ser un objeto con factores DJ1948."
    else:
        factores_limpios = {}
        for k, v in factores.items():
            clave = str(k).strip()
            if not re.fullmatch(r"(?:[89]|1[0-6])", clave):
                errores["factores"] = f"Factor '{clave}' fuera del rango permitido (8 a 16)."
                break
            try:
                valor = float(v)
            except (TypeError, ValueError):
                errores["factores"] = f"Valor inválido para factor '{clave}'."
                break
            if valor < 0 or valor > 1:
                errores["factores"] = f"Factor '{clave}' debe estar entre 0 y 1."
                break
            factores_limpios[clave] = valor

    if errores:
        return None, errores

    doc = CalificacionTributaria(
        ejercicio=ejercicio,
        instrumento=instrumento,
        secuencia_evento=secuencia,
        fecha_pago=item.get("fecha_pago", ""),
        descripcion=item.get("descripcion", ""),
        isfut_isift=item.get("isfut_isift", ""),
        origen=item.get("origen", ""),
        factor_actualizacion=item.get("factor_actualizacion", 1.0),
        fuente_ingreso=item.get("fuente_ingreso", "API REST"),
        ultima_modificacion=item.get("ultima_modificacion", "Original"),
        factores=factores_limpios,
    )
    return doc, None


def _serializar_calificacion(doc: CalificacionTributaria) -> dict:
    return {
        "id": str(doc.id),
        "ejercicio": doc.ejercicio,
        "instrumento": doc.instrumento,
        "secuencia_evento": doc.secuencia_evento,
        "fecha_pago": doc.fecha_pago,
        "descripcion": doc.descripcion,
        "isfut_isift": doc.isfut_isift,
        "origen": doc.origen,
        "factor_actualizacion": doc.factor_actualizacion,
        "fuente_ingreso": doc.fuente_ingreso,
        "ultima_modificacion": doc.ultima_modificacion,
        "factores": doc.factores,
    }


class CalificacionApiView(APIView):
    authentication_classes = [BlacklistedJWTAuthentication]

    def get(self, request):
        if not _tiene_rol(request, {"Administrador", "Operador", "Corredor", "Auditor"}):
            return Response({"error": "Sin permisos."}, status=status.HTTP_403_FORBIDDEN)

        docs = CalificacionTributaria.objects.order_by("-id")
        return Response([_serializar_calificacion(d) for d in docs], status=status.HTTP_200_OK)

    def post(self, request):
        if not _tiene_rol(request, {"Administrador", "Operador", "Corredor"}):
            return Response({"error": "Sin permisos para crear calificaciones."}, status=status.HTTP_403_FORBIDDEN)

        username = getattr(request.user, "username", "")
        rol = getattr(request.user, "role", "Desconocido")
        payload = request.data

        if isinstance(payload, list):
            guardados = []
            rechazados = []
            for idx, item in enumerate(payload):
                if not isinstance(item, dict):
                    rechazados.append({"indice": idx, "error": "Elemento debe ser objeto JSON."})
                    continue
                doc, errores = _validar_y_construir_calificacion(item)
                if errores:
                    rechazados.append({"indice": idx, "errores": errores})
                    continue
                try:
                    doc.save()
                    guardados.append(_serializar_calificacion(doc))
                except Exception as exc:
                    rechazados.append({"indice": idx, "error": str(exc)})

            _registrar_auditoria(
                username,
                "CARGA_MASIVA_DJ1948",
                f"Guardados: {len(guardados)}, Rechazados: {len(rechazados)}",
                rol=rol,
            )
            return Response(
                {
                    "guardados_count": len(guardados),
                    "rechazados_count": len(rechazados),
                    "guardados": guardados,
                    "rechazados": rechazados,
                },
                status=status.HTTP_207_MULTI_STATUS,
            )

        if not isinstance(payload, dict):
            return Response({"error": "Payload JSON inválido."}, status=status.HTTP_400_BAD_REQUEST)

        doc, errores = _validar_y_construir_calificacion(payload)
        if errores:
            return Response({"errores": errores}, status=status.HTTP_400_BAD_REQUEST)

        doc.save()
        _registrar_auditoria(username, "CREAR_DJ1948", f"ID {doc.id} ({doc.instrumento})", rol=rol)
        return Response(_serializar_calificacion(doc), status=status.HTTP_201_CREATED)


class DetalleCalificacionApiView(APIView):
    authentication_classes = [BlacklistedJWTAuthentication]

    def _get_doc(self, id: str):
        try:
            return CalificacionTributaria.objects.get(id=id)
        except (DoesNotExist, ValidationError):
            return None

    def get(self, request, id: str):
        if not _tiene_rol(request, {"Administrador", "Operador", "Corredor", "Auditor"}):
            return Response({"error": "Sin permisos."}, status=status.HTTP_403_FORBIDDEN)
        doc = self._get_doc(id)
        if not doc:
            return Response({"error": "Calificación no encontrada."}, status=status.HTTP_404_NOT_FOUND)
        return Response(_serializar_calificacion(doc), status=status.HTTP_200_OK)

    def put(self, request, id: str):
        return self._actualizar(request, id, parcial=False)

    def patch(self, request, id: str):
        return self._actualizar(request, id, parcial=True)

    def _actualizar(self, request, id: str, parcial: bool):
        if not _tiene_rol(request, {"Administrador", "Operador", "Corredor"}):
            return Response({"error": "Sin permisos."}, status=status.HTTP_403_FORBIDDEN)
        doc = self._get_doc(id)
        if not doc:
            return Response({"error": "Calificación no encontrada."}, status=status.HTTP_404_NOT_FOUND)

        data = request.data if isinstance(request.data, dict) else {}
        base = _serializar_calificacion(doc) if parcial else {}
        base.pop("id", None)
        base.update(data)

        nuevo_doc, errores = _validar_y_construir_calificacion(base)
        if errores:
            return Response({"errores": errores}, status=status.HTTP_400_BAD_REQUEST)

        for campo in (
            "ejercicio",
            "instrumento",
            "secuencia_evento",
            "fecha_pago",
            "descripcion",
            "isfut_isift",
            "origen",
            "factor_actualizacion",
            "fuente_ingreso",
            "ultima_modificacion",
            "factores",
        ):
            setattr(doc, campo, getattr(nuevo_doc, campo))
        doc.save()

        _registrar_auditoria(
            request.user.username,
            "ACTUALIZAR_DJ1948",
            f"ID {doc.id}",
            rol=getattr(request.user, "role", "Desconocido"),
        )
        return Response(_serializar_calificacion(doc), status=status.HTTP_200_OK)

    def delete(self, request, id: str):
        if not _tiene_rol(request, {"Administrador"}):
            return Response({"error": "Solo Administrador puede eliminar."}, status=status.HTTP_403_FORBIDDEN)
        doc = self._get_doc(id)
        if not doc:
            return Response({"error": "Calificación no encontrada."}, status=status.HTTP_404_NOT_FOUND)
        doc.delete()
        _registrar_auditoria(
            request.user.username,
            "ELIMINAR_DJ1948",
            f"ID {id}",
            rol=getattr(request.user, "role", "Desconocido"),
        )
        return Response({"mensaje": "Eliminada correctamente."}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Usuarios (RBAC Administrador)
# ---------------------------------------------------------------------------

class RegistrarUsuarioApiView(APIView):
    authentication_classes = [BlacklistedJWTAuthentication]

    def get(self, request):
        if not _tiene_rol(request, {"Administrador"}):
            return Response({"error": "Solo Administrador."}, status=status.HTTP_403_FORBIDDEN)

        usuarios = [
            {
                "id": str(u.id),
                "username": u.username,
                "nombre": u.nombre,
                "email": u.email,
                "role": u.role,
                "is_active": u.is_active,
            }
            for u in UsuarioMongo.objects.all()
        ]
        return Response(usuarios, status=status.HTTP_200_OK)

    def post(self, request):
        if not _tiene_rol(request, {"Administrador"}):
            return Response({"error": "Solo Administrador."}, status=status.HTTP_403_FORBIDDEN)

        username = (request.data.get("username") or "").strip()
        password = request.data.get("password") or ""
        role = (request.data.get("role") or "Corredor").strip()

        if not username or not password:
            return Response({"error": "username y password requeridos."}, status=status.HTTP_400_BAD_REQUEST)
        if UsuarioMongo.objects(username=username).first():
            return Response({"error": "Usuario ya existe."}, status=status.HTTP_409_CONFLICT)

        usuario = UsuarioMongo(
            username=username,
            nombre=(request.data.get("nombre") or "").strip(),
            email=(request.data.get("email") or "").strip(),
            password=make_password(password),
            role=role,
            is_active=True,
        )
        usuario.save()
        _registrar_auditoria(
            request.user.username,
            "CREAR_USUARIO",
            f"Usuario {username} ({role})",
            rol=getattr(request.user, "role", "Desconocido"),
        )
        return Response(
            {"id": str(usuario.id), "username": usuario.username, "role": usuario.role},
            status=status.HTTP_201_CREATED,
        )


class AdminUserDetailView(APIView):
    authentication_classes = [BlacklistedJWTAuthentication]

    def get(self, request, id: str):
        if not _tiene_rol(request, {"Administrador"}):
            return Response({"error": "Solo Administrador."}, status=status.HTTP_403_FORBIDDEN)
        try:
            u = UsuarioMongo.objects.get(id=id)
        except (DoesNotExist, ValidationError):
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {"id": str(u.id), "username": u.username, "role": u.role, "is_active": u.is_active},
            status=status.HTTP_200_OK,
        )

    def patch(self, request, id: str):
        if not _tiene_rol(request, {"Administrador"}):
            return Response({"error": "Solo Administrador."}, status=status.HTTP_403_FORBIDDEN)
        try:
            u = UsuarioMongo.objects.get(id=id)
        except (DoesNotExist, ValidationError):
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        if "role" in request.data:
            u.role = request.data["role"]
        if "is_active" in request.data:
            u.is_active = bool(request.data["is_active"])
        u.save()
        _registrar_auditoria(
            request.user.username,
            "ACTUALIZAR_USUARIO",
            f"ID {id}",
            rol=getattr(request.user, "role", "Desconocido"),
        )
        return Response(
            {"id": str(u.id), "username": u.username, "role": u.role, "is_active": u.is_active},
            status=status.HTTP_200_OK,
        )

    def delete(self, request, id: str):
        if not _tiene_rol(request, {"Administrador"}):
            return Response({"error": "Solo Administrador."}, status=status.HTTP_403_FORBIDDEN)
        try:
            u = UsuarioMongo.objects.get(id=id)
        except (DoesNotExist, ValidationError):
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_404_NOT_FOUND)
        u.delete()
        _registrar_auditoria(
            request.user.username,
            "ELIMINAR_USUARIO",
            f"ID {id}",
            rol=getattr(request.user, "role", "Desconocido"),
        )
        return Response({"mensaje": "Usuario eliminado."}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Auditoría
# ---------------------------------------------------------------------------

class BitacoraAuditoriaView(APIView):
    authentication_classes = [BlacklistedJWTAuthentication]

    def get(self, request):
        if not _tiene_rol(request, {"Administrador", "Auditor"}):
            return Response({"error": "Sin permisos."}, status=status.HTTP_403_FORBIDDEN)

        registros = [
            {
                "id": str(a.id),
                "usuario": a.usuario,
                "rol": a.rol,
                "accion": a.accion,
                "detalle": a.detalle,
                "fecha": a.fecha.isoformat() if getattr(a, "fecha", None) else None,
            }
            for a in MovimientoAuditoria.objects.order_by("-fecha")[:200]
        ]
        return Response(registros, status=status.HTTP_200_OK)