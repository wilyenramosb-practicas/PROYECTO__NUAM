import datetime
import re
from django.contrib.auth.hashers import identify_hasher, make_password
from rest_framework import serializers
from .models import CalificacionTributaria, UsuarioMongo, MovimientoAuditoria

FACTORES_8_A_16_KEYS = {
    "factor_08", "factor_09", "factor_10",
    "factor_11", "factor_12", "factor_13",
    "factor_14", "factor_15", "factor_16",
    "8", "9", "10", "11", "12", "13", "14", "15", "16",
}


def validar_suma_factores_8_16(factores_dict):
    if not factores_dict or not isinstance(factores_dict, dict):
        return 0.0

    suma = 0.0
    for clave, valor in factores_dict.items():
        clave_norm = str(clave).strip().lower()
        if clave_norm in FACTORES_8_A_16_KEYS:
            try:
                num = float(valor)
            except (TypeError, ValueError):
                raise serializers.ValidationError(
                    f"El factor '{clave}' debe ser numérico."
                )
            if num < 0:
                raise serializers.ValidationError(
                    f"El factor '{clave}' no puede ser negativo."
                )
            suma += num

    if suma > 1.0 + 1e-6:
        raise serializers.ValidationError(
            f"La suma de los factores del 8 al 16 ({round(suma, 6)}) supera el límite legal de 1.0."
        )
    return round(suma, 8)


class SerializerCalificacion(serializers.Serializer):
    ejercicio = serializers.IntegerField(required=True, help_text="Año o ejercicio tributario")
    instrumento = serializers.CharField(required=True, max_length=100, help_text="Nombre o codigo de ingreso")
    secuencia_evento = serializers.IntegerField(required=True, help_text="Numero de secuencia del evento")

    # Campos opcionales que envía el frontend
    fecha_pago = serializers.CharField(required=False, allow_blank=True, default="")
    descripcion = serializers.CharField(required=False, allow_blank=True, default="")
    isfut_isift = serializers.CharField(required=False, allow_blank=True, default="")
    origen = serializers.CharField(required=False, allow_blank=True, default="")
    factor_actualizacion = serializers.FloatField(required=False, default=1.0)
    fuente_ingreso = serializers.CharField(required=False, allow_blank=True, default="")
    ultima_modificacion = serializers.CharField(required=False, allow_blank=True, default="Original")
    factores = serializers.DictField(required=False, default=dict)

    def validate_ejercicio(self, value):
        if not (2000 <= value <= 2026):
            raise serializers.ValidationError("El año del ejercicio debe estar entre 2000 y 2026")
        return value

    def validate_instrumento(self, name):
        if not name.strip():
            raise serializers.ValidationError("No puedes dejar espacios en blanco")
        return name.strip().lower()

    def validate(self, data):
        ejercicio = data.get(
            "ejercicio",
            getattr(self.instance, "ejercicio", None),
        )
        instrumento = data.get(
            "instrumento",
            getattr(self.instance, "instrumento", None),
        )
        secuencia_evento = data.get(
            "secuencia_evento",
            getattr(self.instance, "secuencia_evento", None),
        )
        factores = data.get(
            "factores",
            getattr(self.instance, "factores", {}) if self.instance is not None else {},
        )
        validar_suma_factores_8_16(factores)

        if ejercicio is not None and instrumento and secuencia_evento is not None:
            query = CalificacionTributaria.objects(
                ejercicio=ejercicio,
                instrumento=instrumento,
                secuencia_evento=secuencia_evento,
            )

            # Si estamos editando un registro existente, excluimos su propio ID
            if self.instance is not None:
                query = query.filter(id__ne=self.instance.id)

            if query.first():
                raise serializers.ValidationError(
                    "Ya existe otra calificación tributaria con ese ejercicio, instrumento y secuencia."
                )

        return data

    def create(self, validated_data):
        # Si validated_data es una lista (por la carga masiva many=True)
        if isinstance(validated_data, list):
            resultados = []
            for item in validated_data:
                ejercicio = item.get("ejercicio")
                instrumento = item.get("instrumento")
                secuencia_evento = item.get("secuencia_evento")

                obj = CalificacionTributaria.objects(
                    ejercicio=ejercicio,
                    instrumento=instrumento,
                    secuencia_evento=secuencia_evento,
                ).first()

                if obj:
                    for key, value in item.items():
                        setattr(obj, key, value)
                    obj.save()
                    resultados.append(obj)
                else:
                    resultados.append(CalificacionTributaria(**item).save())
            return resultados

        # Si es un solo registro individual
        ejercicio = validated_data.get("ejercicio")
        instrumento = validated_data.get("instrumento")
        secuencia_evento = validated_data.get("secuencia_evento")

        obj = CalificacionTributaria.objects(
            ejercicio=ejercicio,
            instrumento=instrumento,
            secuencia_evento=secuencia_evento,
        ).first()

        if obj:
            for key, value in validated_data.items():
                setattr(obj, key, value)
            obj.save()
            return obj
        else:
            return CalificacionTributaria(**validated_data).save()

    def update(self, instance, validated_data):
        for key, value in validated_data.items():
            setattr(instance, key, value)
        if "ultima_modificacion" not in validated_data or not validated_data["ultima_modificacion"]:
            instance.ultima_modificacion = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        instance.save()
        return instance


class AdminUserSerializer(serializers.Serializer):
    username = serializers.CharField(required=True, min_length=3, max_length=20)
    nombre = serializers.CharField(required=True, min_length=3, max_length=60)
    email = serializers.EmailField(required=True)
    password = serializers.CharField(required=True, min_length=6, max_length=256, write_only=True)
    role = serializers.CharField(required=False, default="Corredor")
    is_active = serializers.BooleanField(required=False, default=True)

    def validate_username(self, value):
        limpio = value.strip()
        if not limpio:
            raise serializers.ValidationError("El nombre de usuario es obligatorio.")
        if limpio.isdigit():
            raise serializers.ValidationError("El nombre de usuario no puede contener solo números.")
        if UsuarioMongo.objects(username=limpio).first():
            raise serializers.ValidationError("Ese nombre de usuario ya existe.")
        return limpio

    def validate_nombre(self, value):
        limpio = value.strip()
        if not limpio:
            raise serializers.ValidationError("El nombre es obligatorio.")
        if re.search(r"\d", limpio):
            raise serializers.ValidationError("El nombre no puede contener números.")
        return limpio

    def validate_email(self, value):
        limpio = value.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", limpio):
            raise serializers.ValidationError("Ingresa un correo electrónico válido.")
        return limpio

    def create(self, validated_data):
        raw_password = validated_data["password"]
        try:
            identify_hasher(raw_password)
            hashed_password = raw_password
        except Exception:
            hashed_password = make_password(raw_password)

        usuario = UsuarioMongo(
            username=validated_data["username"],
            nombre=validated_data["nombre"],
            email=validated_data["email"],
            password=hashed_password,
            role=validated_data.get("role") or "Corredor",
            is_active=validated_data.get("is_active", True),
        )
        usuario.save()
        return usuario


class SerializerMovimientoAuditoria(serializers.Serializer):
    id = serializers.CharField(read_only=True)
    fecha = serializers.DateTimeField(read_only=True, format="%Y-%m-%d %H:%M:%S")
    usuario = serializers.CharField(required=True, max_length=150)
    rol = serializers.CharField(required=False, default="Desconocido", max_length=50)
    accion = serializers.CharField(required=True, max_length=80)
    detalle = serializers.CharField(required=True)

    def validate_usuario(self, value):
        limpio = value.strip()
        if not limpio:
            raise serializers.ValidationError("El usuario es obligatorio para el registro de auditoría.")
        return limpio

    def validate_accion(self, value):
        limpio = value.strip().upper()
        if not limpio:
            raise serializers.ValidationError("La acción es obligatoria para el registro de auditoría.")
        return limpio

    def create(self, validated_data):
        movimiento = MovimientoAuditoria(
            usuario=validated_data["usuario"],
            rol=validated_data.get("rol") or "Desconocido",
            accion=validated_data["accion"],
            detalle=validated_data["detalle"],
        )
        movimiento.save()
        return movimiento