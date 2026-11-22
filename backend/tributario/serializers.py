from rest_framework import serializers
from .models import CalificacionTributaria
from django.contrib.auth.models import User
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

class AdminUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'is_active', 'password', 'groups']

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        user = User(**validated_data)
        if password:
            user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance

class AdminUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'is_active', 'password', 'groups']

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        user = User(**validated_data)
        if password:
            user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance