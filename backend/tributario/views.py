from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .serializers import SerializerCalificacion, AdminUserSerializer
from rest_framework.permissions import AllowAny, IsAuthenticated, BasePermission
from rest_framework.exceptions import NotFound
from .models import CalificacionTributaria, UsuarioMongo
from django.core.cache import cache
MAX_INTENTOS = 3
TIEMPO_BLOQUEO_SEG = 300


class EsAdmin(BasePermission):
    def has_permission(self, request, view):
        # Permiso adaptado o abierto para desarrollo con MongoDB
        return True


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

        # 1. Verificar si está bloqueado por exceso de intentos
        if cache.get(clave_bloqueo):
            return Response(
                {
                    "error": "Has superado el máximo de intentos fallidos. Intenta nuevamente en unos minutos.",
                    "bloqueado": True,
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        # 2. Acceso inmediato al admin principal por defecto
        if usuario_ingresado == "admin" and contrasena_ingresada == "admin123":
            cache.delete(clave_intentos)
            cache.delete(clave_bloqueo)
            return Response(
                {
                    "mensaje": "Login exitoso",
                    "token": "token-fijo-de-prueba-xyz123",
                    "usuario": "admin",
                    "role": "Administrador",
                    "rol": "Administrador",
                },
                status=status.HTTP_200_OK,
            )

        # 3. Buscar usuario en MongoDB por username
        user_encontrado = UsuarioMongo.objects(username=usuario_ingresado).first()

        if user_encontrado:
            # Revisar si la cuenta está desactivada antes de validar contraseña
            if getattr(user_encontrado, "is_active", True) is False:
                return Response(
                    {
                        "error": "Esta cuenta se encuentra desactivada. Contacta al administrador de TI.",
                        "desactivado": True,
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            if user_encontrado.password == contrasena_ingresada:
                cache.delete(clave_intentos)
                cache.delete(clave_bloqueo)
                return Response(
                    {
                        "mensaje": "Login exitoso",
                        "token": "token-mongo-jwt-xyz123",
                        "usuario": user_encontrado.username,
                        "role": user_encontrado.role,
                        "rol": user_encontrado.role,
                    },
                    status=status.HTTP_200_OK,
                )

        # 4. Credenciales inválidas: sumar intento fallido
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
            status=status.HTTP_400_BAD_REQUEST,)

class RegistrarUsuarioApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        usuarios = UsuarioMongo.objects()
        data = []
        for u in usuarios:
            nombre_val = getattr(u, 'nombre', '-')
            data.append({
                "id": str(u.id),  # ID de MongoDB convertido a string para React
                "username": u.username,
                "nombre": nombre_val,
                "nombre_completo": nombre_val,
                "email": getattr(u, 'email', '-'),
                "role": getattr(u, 'role', 'Administrador'),
                "rol": getattr(u, 'role', 'Administrador'),
                "is_active": getattr(u, 'is_active', True),
                "estado": "Activo" if getattr(u, 'is_active', True) else "Desactivado"
            })
        return Response(data, status=status.HTTP_200_OK)

    def post(self, request):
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
            "password": request.data.get("password") or request.data.get("contraseña") or "",
            "role": request.data.get("role") or request.data.get("rol") or "Corredor",
        }

        serializer = AdminUserSerializer(data=payload)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        nuevo_usuario = serializer.save()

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
        return Response(
            {"mensaje": "Sesión cerrada exitosamente."},
            status=status.HTTP_200_OK
        )


class AdminUserDetailView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def put(self, request, pk):
        try:
            # Buscamos primero por username (ej: 'wil') y si no, por ID de Mongo
            usuario = UsuarioMongo.objects(username=pk).first()
            if not usuario:
                usuario = UsuarioMongo.objects(id=pk).first()

            if not usuario:
                raise NotFound("Usuario no encontrado")

            # Actualizar campos enviados
            if "is_active" in request.data:
                usuario.is_active = request.data.get("is_active")
            if "nombre" in request.data:
                usuario.nombre = request.data.get("nombre")
            if "email" in request.data:
                usuario.email = request.data.get("email")
            if "rol" in request.data or "role" in request.data:
                usuario.role = request.data.get("rol") or request.data.get("role")

            usuario.save()

            return Response({
                "mensaje": "Usuario modificado",
                "data": {
                    "id": str(usuario.id),
                    "username": usuario.username,
                    "nombre": getattr(usuario, 'nombre', '-'),
                    "email": getattr(usuario, 'email', '-'),
                    "rol": getattr(usuario, 'role', 'Corredor'),
                    "is_active": getattr(usuario, 'is_active', True)
                }
            }, status=status.HTTP_200_OK)
        except Exception:
            raise NotFound("Usuario no encontrado o error en la actualización")

    def patch(self, request, pk):
        return self.put(request, pk)

    def delete(self, request, pk):
        try:
            usuario = UsuarioMongo.objects(username=pk).first() or UsuarioMongo.objects(id=pk).first()
            if not usuario:
                raise NotFound("Usuario no encontrado")
            usuario.delete()
            return Response({"mensaje": "Usuario eliminado"}, status=status.HTTP_200_OK)
        except Exception:
            raise NotFound("Usuario no encontrado")


class CalificacionApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            registros = CalificacionTributaria.objects.all()
            data = []
            for r in registros:
                data.append({
                    "id": str(r.id),
                    "ejercicio": getattr(r, 'ejercicio', 2026),
                    "instrumento": getattr(r, 'instrumento', '-'),
                    "fecha_pago": getattr(r, 'fecha_pago', '-'),
                    "descripcion": getattr(r, 'descripcion', '-'),
                    "secuencia_evento": getattr(r, 'secuencia_evento', 1), # <--- Corregido a secuencia_evento
                    "isfut_isift": getattr(r, 'isfut_isift', '-'),
                    "origen": getattr(r, 'origen', 'Carga'),
                    "factor_actualizacion": getattr(r, 'factor_actualizacion', 1.0),
                })
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request):
        datos = request.data
        is_many = isinstance(datos, list)

        serializer = SerializerCalificacion(data=datos, many=is_many)

        if serializer.is_valid():
            serializer.save()
            return Response({"mensaje": "¡Guardado con éxito!"}, status=status.HTTP_201_CREATED)
        
        print("❌ ERROR 400 DETALLADO EN EL SERIALIZADOR:", serializer.errors)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class DetalleCalificacionApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, id):
        try:
            registro = CalificacionTributaria.objects.get(id=id)
            serializer = SerializerCalificacion(registro)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except CalificacionTributaria.DoesNotExist:
            raise NotFound("No se encontró el registro con el ID proporcionado.")

    def put(self, request, id):
        try:
            registro = CalificacionTributaria.objects.get(id=id)
            serializer = SerializerCalificacion(registro, data=request.data, partial=True)

            if serializer.is_valid():
                serializer.save()
                return Response({
                    "mensaje": "Calificación tributaria modificada",
                    "data": serializer.data
                }, status=status.HTTP_200_OK)
            
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except CalificacionTributaria.DoesNotExist:
            raise NotFound("No se encontró el registro con el ID proporcionado")

    def patch(self, request, id):
        return self.put(request, id)

    def delete(self, request, id):
        try:
            registro = CalificacionTributaria.objects.get(id=id)
            registro.delete()
            return Response({
                'mensaje': 'Calificación tributaria eliminada correctamente'
            }, status=status.HTTP_200_OK)
        except CalificacionTributaria.DoesNotExist:
            raise NotFound("No se encontró el registro con el ID proporcionado")