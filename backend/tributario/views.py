from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .serializers import (
    SerializerCalificacion,
    AdminUserSerializer,
    SerializerMovimientoAuditoria,
)
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.exceptions import NotFound
from .models import CalificacionTributaria, UsuarioMongo, MovimientoAuditoria
from django.core.cache import cache
import datetime
import jwt
from django.conf import settings
from django.contrib.auth.hashers import check_password, identify_hasher, make_password

MAX_INTENTOS = int(getattr(settings, "LOGIN_MAX_INTENTOS", 3))
TIEMPO_BLOQUEO_SEG = int(getattr(settings, "LOGIN_BLOQUEO_SEG", 300))
JWT_EXP_MINUTES = int(getattr(settings, "JWT_EXP_MINUTES", 480))
JWT_BLACKLIST_PREFIX = getattr(settings, "JWT_BLACKLIST_CACHE_PREFIX", "jwt_revoked:")
JWT_ENFORCE_AUTH = bool(getattr(settings, "JWT_ENFORCE_AUTH", True))


class EsAdmin(BasePermission):
    def has_permission(self, request, view):
        return True


def _extraer_token_crudo(request):
    auth_header = (request.headers.get("Authorization") or "").strip()
    if not auth_header:
        return None
    partes = auth_header.split(" ", 1)
    if len(partes) == 2 and partes[0].lower() in ("bearer", "token"):
        return partes[1].strip() or None
    return partes[0].strip() or None


def _generar_token_jwt(sub, username, rol):
    ahora = datetime.datetime.now(datetime.timezone.utc)
    exp_dt = ahora + datetime.timedelta(minutes=JWT_EXP_MINUTES)
    payload = {
        "sub": str(sub),
        "username": username,
        "rol": rol,
        "iat": int(ahora.timestamp()),
        "exp": int(exp_dt.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def _decodificar_token(request):
    token = _extraer_token_crudo(request)
    if not token:
        return None
    if cache.get(f"{JWT_BLACKLIST_PREFIX}{token}"):
        return None
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def _requerir_roles(request, roles_permitidos):
    token = _extraer_token_crudo(request)

    if not token:
        if not JWT_ENFORCE_AUTH:
            usuario, rol = _resolver_actor_headers(request)
            claims_fallback = {"username": usuario, "rol": rol}
            rol_norm = rol.strip().lower()
            permitidos_norm = {str(r).strip().lower() for r in roles_permitidos}
            if rol_norm not in permitidos_norm:
                return None, Response(
                    {"error": "No tienes permisos suficientes para realizar esta acción."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            return claims_fallback, None

        return None, Response(
            {"error": "Autenticación requerida. Envía un token Bearer válido."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if cache.get(f"{JWT_BLACKLIST_PREFIX}{token}"):
        return None, Response(
            {"error": "El token ha sido revocado. Inicia sesión nuevamente."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        claims = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        return None, Response(
            {"error": "El token JWT ha expirado."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    except jwt.InvalidTokenError:
        return None, Response(
            {"error": "Token JWT inválido."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    rol_actual = str(claims.get("rol") or "").strip().lower()
    permitidos_norm = {str(r).strip().lower() for r in roles_permitidos}
    if rol_actual not in permitidos_norm:
        return None, Response(
            {"error": "No tienes permisos suficientes para realizar esta acción."},
            status=status.HTTP_403_FORBIDDEN,
        )

    return claims, None


def _es_password_hasheada(valor: str) -> bool:
    if not valor:
        return False
    try:
        identify_hasher(valor)
        return True
    except Exception:
        return False


def _hashear_password(password_plana: str) -> str:
    if _es_password_hasheada(password_plana):
        return password_plana
    return make_password(password_plana)


def _verificar_password(password_ingresada: str, password_guardada: str) -> bool:
    if not password_ingresada or not password_guardada:
        return False
    if _es_password_hasheada(password_guardada):
        return check_password(password_ingresada, password_guardada)
    # Compatibilidad temporal si quedó alguna clave antigua en texto plano
    return password_ingresada == password_guardada


def _resolver_actor_headers(request):
    usuario = (
        request.headers.get("X-User-Name")
        or request.headers.get("X-Usuario")
        or (request.data.get("usuario") if isinstance(request.data, dict) else None)
        or (request.data.get("username") if isinstance(request.data, dict) else None)
        or "sistema"
    )
    rol = (
        request.headers.get("X-User-Role")
        or request.headers.get("X-Rol")
        or (request.data.get("rol") if isinstance(request.data, dict) else None)
        or (request.data.get("role") if isinstance(request.data, dict) else None)
        or "Corredor"
    )
    return str(usuario).strip() or "sistema", str(rol).strip() or "Corredor"


def _resolver_actor(request):
    claims = _decodificar_token(request)
    if claims:
        usuario_jwt = str(claims.get("username") or "").strip()
        rol_jwt = str(claims.get("rol") or "").strip()
        if usuario_jwt:
            return usuario_jwt, rol_jwt or "Corredor"

    return _resolver_actor_headers(request)


def _registrar_auditoria(request, accion, detalle, usuario_override=None, rol_override=None):
    usuario, rol = _resolver_actor(request)
    serializer = SerializerMovimientoAuditoria(
        data={
            "usuario": usuario_override or usuario,
            "rol": rol_override or rol,
            "accion": accion,
            "detalle": detalle,
        }
    )
    if serializer.is_valid():
        serializer.save()


def _es_auditor(request):
    _, rol = _resolver_actor(request)
    return rol.lower() == "auditor"


class LoginApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        usuario_ingresado = (
            request.data.get("username") or request.data.get("usuario") or ""
        ).strip()
        contrasena_ingresada = (
            request.data.get("password") or request.data.get("contraseña") or ""
        )

        clave_base = usuario_ingresado.lower() if usuario_ingresado else "anonimo"
        clave_intentos = f"login_intentos:{clave_base}"
        clave_bloqueo = f"login_bloqueado:{clave_base}"

        if cache.get(clave_bloqueo):
            return Response(
                {
                    "error": "Has superado el máximo de intentos fallidos. Intenta nuevamente en unos minutos.",
                    "bloqueado": True,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        admin_user = getattr(settings, "ADMIN_FALLBACK_USERNAME", "admin")
        admin_pass = getattr(settings, "ADMIN_FALLBACK_PASSWORD", "admin123")

        if usuario_ingresado == admin_user and contrasena_ingresada == admin_pass:
            cache.delete(clave_intentos)
            cache.delete(clave_bloqueo)
            token_jwt = _generar_token_jwt("admin", admin_user, "Administrador")
            return Response(
                {
                    "mensaje": "Login exitoso",
                    "token": token_jwt,
                    "usuario": admin_user,
                    "role": "Administrador",
                    "rol": "Administrador",
                },
                status=status.HTTP_200_OK,
            )

        user_encontrado = UsuarioMongo.objects(username=usuario_ingresado).first()

        if user_encontrado:
            if getattr(user_encontrado, "is_active", True) is False:
                return Response(
                    {
                        "error": "Esta cuenta se encuentra desactivada. Contacta al administrador de TI.",
                        "desactivado": True,
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            if _verificar_password(contrasena_ingresada, user_encontrado.password):
                if not _es_password_hasheada(user_encontrado.password):
                    user_encontrado.password = _hashear_password(contrasena_ingresada)
                    user_encontrado.save()

                cache.delete(clave_intentos)
                cache.delete(clave_bloqueo)
                token_jwt = _generar_token_jwt(
                    user_encontrado.id,
                    user_encontrado.username,
                    user_encontrado.role,
                )
                return Response(
                    {
                        "mensaje": "Login exitoso",
                        "token": token_jwt,
                        "usuario": user_encontrado.username,
                        "role": user_encontrado.role,
                        "rol": user_encontrado.role,
                    },
                    status=status.HTTP_200_OK,
                )

        intentos = cache.get(clave_intentos, 0) + 1

        if intentos >= MAX_INTENTOS:
            cache.set(clave_bloqueo, True, timeout=TIEMPO_BLOQUEO_SEG)
            cache.delete(clave_intentos)
            return Response(
                {
                    "error": f"Demasiados intentos fallidos ({MAX_INTENTOS}). Cuenta bloqueada temporalmente por 5 minutos.",
                    "bloqueado": True,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        cache.set(clave_intentos, intentos, timeout=TIEMPO_BLOQUEO_SEG)
        restantes = MAX_INTENTOS - intentos

        return Response(
            {
                "error": f"Credenciales inválidas. Te quedan {restantes} intento(s) antes del bloqueo temporal.",
                "intentos_restantes": restantes,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )


class RegistrarUsuarioApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        _, err_resp = _requerir_roles(request, {"Administrador"})
        if err_resp:
            return err_resp

        usuarios = UsuarioMongo.objects()
        data = []
        for u in usuarios:
            nombre_val = getattr(u, "nombre", "-")
            data.append({
                "id": str(u.id),
                "username": u.username,
                "nombre": nombre_val,
                "nombre_completo": nombre_val,
                "email": getattr(u, "email", "-"),
                "role": getattr(u, "role", "Administrador"),
                "rol": getattr(u, "role", "Administrador"),
                "is_active": getattr(u, "is_active", True),
                "estado": "Activo" if getattr(u, "is_active", True) else "Desactivado",
            })
        return Response(data, status=status.HTTP_200_OK)

    def post(self, request):
        claims, err_resp = _requerir_roles(request, {"Administrador"})
        if err_resp:
            return err_resp

        password_raw = (
            request.data.get("password") or request.data.get("contraseña") or ""
        )

        payload = {
            "username": request.data.get("username") or request.data.get("usuario") or "",
            "nombre": (
                request.data.get("nombre")
                or request.data.get("nombreCompleto")
                or request.data.get("nombre_completo")
                or request.data.get("name")
                or ""
            ),
            "email": request.data.get("email") or request.data.get("correo") or "",
            "password": _hashear_password(password_raw) if password_raw else "",
            "role": request.data.get("role") or request.data.get("rol") or "Corredor",
        }

        serializer = AdminUserSerializer(data=payload)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        nuevo_usuario = serializer.save()
        _registrar_auditoria(
            request,
            "CREACION_USUARIO",
            f"Usuario '{nuevo_usuario.username}' creado con rol {nuevo_usuario.role}",
            usuario_override=claims.get("username"),
            rol_override=claims.get("rol"),
        )

        return Response(
            {
                "id": str(nuevo_usuario.id),
                "mensaje": "¡Usuario creado con éxito en MongoDB!",
                "usuario": nuevo_usuario.username,
                "nombre": nuevo_usuario.nombre,
                "email": nuevo_usuario.email,
                "rol": nuevo_usuario.role,
                "is_active": nuevo_usuario.is_active,
            },
            status=status.HTTP_201_CREATED,
        )


class LogoutApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        token = _extraer_token_crudo(request)
        if token:
            try:
                claims = jwt.decode(
                    token,
                    settings.SECRET_KEY,
                    algorithms=["HS256"],
                    options={"verify_exp": False},
                )
                exp_ts = claims.get("exp")
                ahora_ts = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
                ttl = max(int(exp_ts) - ahora_ts, 1) if exp_ts else JWT_EXP_MINUTES * 60
                cache.set(f"{JWT_BLACKLIST_PREFIX}{token}", True, timeout=ttl)
            except jwt.InvalidTokenError:
                pass

        return Response(
            {"mensaje": "Sesión cerrada exitosamente."},
            status=status.HTTP_200_OK,
        )


class AdminUserDetailView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def put(self, request, pk):
        claims, err_resp = _requerir_roles(request, {"Administrador"})
        if err_resp:
            return err_resp

        try:
            usuario = UsuarioMongo.objects(username=pk).first()
            if not usuario:
                usuario = UsuarioMongo.objects(id=pk).first()

            if not usuario:
                raise NotFound("Usuario no encontrado")

            if "is_active" in request.data:
                usuario.is_active = request.data.get("is_active")
            if "nombre" in request.data:
                usuario.nombre = request.data.get("nombre")
            if "email" in request.data:
                usuario.email = request.data.get("email")
            if "rol" in request.data or "role" in request.data:
                usuario.role = request.data.get("rol") or request.data.get("role")

            nuevo_password = (
                request.data.get("password") or request.data.get("contraseña")
            )
            if nuevo_password:
                usuario.password = _hashear_password(nuevo_password)

            usuario.save()
            _registrar_auditoria(
                request,
                "MODIFICACION_USUARIO",
                f"Usuario '{usuario.username}' actualizado (rol: {usuario.role}, activo: {usuario.is_active})",
                usuario_override=claims.get("username"),
                rol_override=claims.get("rol"),
            )

            return Response({
                "mensaje": "Usuario modificado",
                "data": {
                    "id": str(usuario.id),
                    "username": usuario.username,
                    "nombre": getattr(usuario, "nombre", "-"),
                    "email": getattr(usuario, "email", "-"),
                    "rol": getattr(usuario, "role", "Corredor"),
                    "is_active": getattr(usuario, "is_active", True),
                },
            }, status=status.HTTP_200_OK)
        except NotFound:
            raise
        except Exception:
            raise NotFound("Usuario no encontrado o error en la actualización")

    def patch(self, request, pk):
        return self.put(request, pk)

    def delete(self, request, pk):
        claims, err_resp = _requerir_roles(request, {"Administrador"})
        if err_resp:
            return err_resp

        try:
            usuario = UsuarioMongo.objects(username=pk).first() or UsuarioMongo.objects(id=pk).first()
            if not usuario:
                raise NotFound("Usuario no encontrado")
            username_eliminado = usuario.username
            usuario.delete()
            _registrar_auditoria(
                request,
                "ELIMINACION_USUARIO",
                f"Usuario '{username_eliminado}' eliminado",
                usuario_override=claims.get("username"),
                rol_override=claims.get("rol"),
            )
            return Response({"mensaje": "Usuario eliminado"}, status=status.HTTP_200_OK)
        except NotFound:
            raise
        except Exception:
            raise NotFound("Usuario no encontrado")


class CalificacionApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        _, err_resp = _requerir_roles(request, {"Corredor", "Auditor", "Administrador"})
        if err_resp:
            return err_resp

        try:
            registros = CalificacionTributaria.objects.all()
            data = []
            for r in registros:
                data.append({
                    "id": str(r.id),
                    "ejercicio": getattr(r, "ejercicio", 2026),
                    "instrumento": getattr(r, "instrumento", "-"),
                    "fecha_pago": getattr(r, "fecha_pago", "-"),
                    "descripcion": getattr(r, "descripcion", "-"),
                    "secuencia_evento": getattr(r, "secuencia_evento", 1),
                    "isfut_isift": getattr(r, "isfut_isift", "-"),
                    "origen": getattr(r, "origen", "Carga"),
                    "factor_actualizacion": getattr(r, "factor_actualizacion", 1.0),
                    "fuente_ingreso": getattr(r, "fuente_ingreso", "Carga Masiva CSV"),
                    "ultima_modificacion": getattr(r, "ultima_modificacion", "Original"),
                    "factores": getattr(r, "factores", {})
                })
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request):
        claims, err_resp = _requerir_roles(request, {"Corredor"})
        if err_resp:
            return err_resp

        datos = request.data
        is_many = isinstance(datos, list)

        if is_many:
            guardados = []
            rechazados = []

            for idx, fila in enumerate(datos):
                row_serializer = SerializerCalificacion(data=fila)
                if row_serializer.is_valid():
                    obj = row_serializer.save()
                    guardados.append(str(getattr(obj, "id", idx)))
                else:
                    rechazados.append({
                        "fila": idx + 1,
                        "errores": row_serializer.errors,
                    })

            _registrar_auditoria(
                request,
                "CARGA_MASIVA_CSV",
                f"Carga masiva: {len(guardados)} guardados, {len(rechazados)} rechazados de {len(datos)} filas.",
                usuario_override=claims.get("username"),
                rol_override=claims.get("rol"),
            )

            if rechazados and guardados:
                return Response(
                    {
                        "mensaje": "Carga masiva procesada con errores parciales.",
                        "guardados_count": len(guardados),
                        "rechazados_count": len(rechazados),
                        "rechazados": rechazados,
                    },
                    status=status.HTTP_207_MULTI_STATUS,
                )

            if rechazados and not guardados:
                return Response(
                    {
                        "mensaje": "Ningún registro del lote fue válido.",
                        "guardados_count": 0,
                        "rechazados_count": len(rechazados),
                        "rechazados": rechazados,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            return Response(
                {
                    "mensaje": "¡Guardado con éxito!",
                    "guardados_count": len(guardados),
                    "rechazados_count": 0,
                },
                status=status.HTTP_201_CREATED,
            )

        serializer = SerializerCalificacion(data=datos)
        if serializer.is_valid():
            guardado = serializer.save()
            inst = getattr(guardado, "instrumento", datos.get("instrumento", "-"))
            ejer = getattr(guardado, "ejercicio", datos.get("ejercicio", "-"))
            sec = getattr(guardado, "secuencia_evento", datos.get("secuencia_evento", "-"))
            _registrar_auditoria(
                request,
                "CREACION_MANUAL",
                f"Instrumento {inst} | Ejercicio {ejer} | Sec. {sec}",
                usuario_override=claims.get("username"),
                rol_override=claims.get("rol"),
            )
            return Response({"mensaje": "¡Guardado con éxito!"}, status=status.HTTP_201_CREATED)

        print("❌ ERROR 400 DETALLADO EN EL SERIALIZADOR:", serializer.errors)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DetalleCalificacionApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, id):
        _, err_resp = _requerir_roles(request, {"Corredor", "Auditor", "Administrador"})
        if err_resp:
            return err_resp

        try:
            registro = CalificacionTributaria.objects.get(id=id)
            serializer = SerializerCalificacion(registro)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except CalificacionTributaria.DoesNotExist:
            raise NotFound("No se encontró el registro con el ID proporcionado.")

    def put(self, request, id):
        claims, err_resp = _requerir_roles(request, {"Corredor"})
        if err_resp:
            return err_resp

        try:
            registro = CalificacionTributaria.objects.get(id=id)
            serializer = SerializerCalificacion(registro, data=request.data, partial=True)

            if serializer.is_valid():
                actualizado = serializer.save()
                _registrar_auditoria(
                    request,
                    "MODIFICACION_CALIFICACION",
                    f"Modificado instrumento {actualizado.instrumento} (Ejercicio {actualizado.ejercicio}, Seq. {actualizado.secuencia_evento})",
                    usuario_override=claims.get("username"),
                    rol_override=claims.get("rol"),
                )
                return Response({
                    "mensaje": "Calificación tributaria modificada",
                    "data": serializer.data,
                }, status=status.HTTP_200_OK)

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except CalificacionTributaria.DoesNotExist:
            raise NotFound("No se encontró el registro con el ID proporcionado")

    def patch(self, request, id):
        return self.put(request, id)

    def delete(self, request, id):
        claims, err_resp = _requerir_roles(request, {"Corredor"})
        if err_resp:
            return err_resp

        try:
            registro = CalificacionTributaria.objects.get(id=id)
            detalle_Elim = f"Eliminado instrumento {registro.instrumento} (Ejercicio {registro.ejercicio}, Seq. {registro.secuencia_evento})"
            registro.delete()
            _registrar_auditoria(
                request,
                "ELIMINACION_CALIFICACION",
                detalle_Elim,
                usuario_override=claims.get("username"),
                rol_override=claims.get("rol"),
            )
            return Response({
                "mensaje": "Calificación tributaria eliminada correctamente",
            }, status=status.HTTP_200_OK)
        except CalificacionTributaria.DoesNotExist:
            raise NotFound("No se encontró el registro con el ID proporcionado")


class BitacoraAuditoriaView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        _, err_resp = _requerir_roles(request, {"Auditor", "Administrador"})
        if err_resp:
            return err_resp

        movimientos = MovimientoAuditoria.objects.order_by("-fecha")[:100]
        serializer = SerializerMovimientoAuditoria(movimientos, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)