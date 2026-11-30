from mongoengine import Document, StringField, IntField, DateTimeField, ReferenceField, BooleanField, FloatField, DictField
import datetime
class CalificacionTributaria(Document):
    # --- Triple Clave Única ---
    ejercicio = IntField(required=True, help_text="Año o ejercicio tributario")
    instrumento = StringField(required=True, max_length=100, help_text="Nombre o codigo de ingreso")
    secuencia_evento = IntField(required=True, help_text="Numero de secuencia del evento")

    # --- Campos adicionales de la plantilla de 29 columnas ---
    fecha_pago = StringField(default="", help_text="Fecha de pago o distribución")
    descripcion = StringField(default="", help_text="Descripción del evento")
    isfut_isift = StringField(default="", help_text="Clasificación ISFUT o ISIFT")
    origen = StringField(default="", help_text="Origen nacional o extranjero")
    factor_actualizacion = FloatField(default=1.0, help_text="Factor de actualización monetaria")
    fuente_ingreso = StringField(default="Carga Masiva CSV", help_text="Fuente de origen del registro")
    ultima_modificacion = StringField(default="Original", help_text="Marca o detalle de última modificación")
    factores = DictField(default=dict)
    meta = {
        'collection': 'calificaciones_tributarias',
        'indexes': [
            {'fields': ('ejercicio', 'instrumento', 'secuencia_evento'), 'unique': True}
        ]
    }

    def __str__(self):
        return f"{self.instrumento} - {self.ejercicio} (Seq: {self.secuencia_evento})"

class CargaArchivo(Document):
    nombre_archivo = StringField(required=True, max_length=255)
    fecha_carga = DateTimeField(default=datetime.datetime.utcnow)
    estado = StringField(default="PENDIENTE", max_length=50)
    registros_procesados = IntField(default=0)

    meta = {'collection': 'cargar_archivos'}

    def __str__(self):
        return f"{self.nombre_archivo} - {self.fecha_carga}"

class RegistroLog(Document):
    carga = ReferenceField(CargaArchivo, reverse_delete_rule=2)
    tipo = StringField(required=True, max_length=20)
    mensaje = StringField(required=True)
    fecha = DateTimeField(default=datetime.datetime.utcnow)

    meta = {'collection': 'registros_logs'}

    def __str__(self):
        return f"[{self.tipo} {self.mensaje[:30]}]"

class UsuarioMongo(Document):
    username = StringField(required=True, unique=True)
    nombre = StringField()
    email = StringField()
    password = StringField(required=True)
    role = StringField(default="Corredor")
    is_active = BooleanField(default=True)  # <-- ESTO ES CLAVE
    fecha_creacion = DateTimeField(default=datetime.datetime.utcnow)

    meta = {'collection': 'usuarios'}

class MovimientoAuditoria(Document):
    fecha = DateTimeField(default=datetime.datetime.utcnow)
    usuario = StringField(required = True, max_length=150)
    rol = StringField(default="Desconocido", max_length=150)
    accion = StringField(required = True, max_length=80)
    detalle = StringField(required = True)

    meta = {
        'collection': 'movimientos_auditoria',
        'ordering': ['-fecha']
            }

    def __str__(self):
        return f"[{self.accion}] {self.usuario} ({self.rol}) - {self.detalle[:40]}"