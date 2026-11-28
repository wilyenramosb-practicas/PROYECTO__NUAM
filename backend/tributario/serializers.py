import re
from rest_framework import serializers
from .models import CalificacionTributaria, UsuarioMongo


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

    def validate_ejercicio(self, value):
        if not (2000 <= value <= 2026):
            raise serializers.ValidationError("El año del ejercicio debe estar entre 2000 y 2026")
        return value

    def validate_instrumento(self, name):
        if not name.strip():
            raise serializers.ValidationError("No puedes dejar espacios en blanco")
        return name.strip().lower()

    def validate(self, data):
        ejercicio = data.get('ejercicio')
        instrumento = data.get('instrumento')
        secuencia_evento = data.get('secuencia_evento')

        # 1. Validar duplicados por la triple clave única (mantiene la integridad)
        duplicado = CalificacionTributaria.objects(
            ejercicio=ejercicio,
            instrumento=instrumento,
            secuencia_evento=secuencia_evento
        ).first()

        if duplicado:
            raise serializers.ValidationError(
                "Ya existe una calificacion tributaria para este ejercicio, instrumento y secuencia."
            )
        
        # 2. La validación de la suma acumulada de factores ha sido desactivada temporalmente 
        # para permitir que todas las cargas entren sin restricciones.
        
        return data

    def create(self, validated_data):
        # Si validated_data es una lista (por la carga masiva many=True)
        if isinstance(validated_data, list):
            resultados = []
            for item in validated_data:
                ejercicio = item.get('ejercicio')
                instrumento = item.get('instrumento')
                secuencia_evento = item.get('secuencia_evento')

                obj = CalificacionTributaria.objects(
                    ejercicio=ejercicio,
                    instrumento=instrumento,
                    secuencia_evento=secuencia_evento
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
        ejercicio = validated_data.get('ejercicio')
        instrumento = validated_data.get('instrumento')
        secuencia_evento = validated_data.get('secuencia_evento')

        obj = CalificacionTributaria.objects(
            ejercicio=ejercicio,
            instrumento=instrumento,
            secuencia_evento=secuencia_evento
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
        instance.save()
        return instance

import re
from rest_framework import serializers
from .models import UsuarioMongo


class AdminUserSerializer(serializers.Serializer):
    username = serializers.CharField(required=True, min_length=3, max_length=20)
    nombre = serializers.CharField(required=True, min_length=3, max_length=60)
    email = serializers.EmailField(required=True)
    password = serializers.CharField(required=True, min_length=6, max_length=128, write_only=True)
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
        usuario = UsuarioMongo(
            username=validated_data["username"],
            nombre=validated_data["nombre"],
            email=validated_data["email"],
            password=validated_data["password"],
            role=validated_data.get("role") or "Corredor",
            is_active=validated_data.get("is_active", True),
        )
        usuario.save()
        return usuario