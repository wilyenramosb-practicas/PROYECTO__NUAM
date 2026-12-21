from mongoengine import Document, StringField, IntField, DateTimeField, ReferenceField, BooleanField, FloatField, DictField
import datetime
import hashlib
import uuid
import jwt
from django.conf import settings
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

class SesionUsuario(Document):
    usuario_id = StringField(required=True, db_index=True)
    username = StringField(required=True, db_index=True)
    rol = StringField(default="Corredor", max_length=50)
    jti = StringField(required=True, unique=True)
    refresh_token_hash = StringField(required=True)
    user_agent = StringField(default="", max_length=300)
    ip_address = StringField(default="", max_length=100)
    revocada = BooleanField(default=False)
    expira_en = DateTimeField(required=True)
    creada_en = DateTimeField(default=datetime.datetime.utcnow)
    ultimo_uso_en = DateTimeField(default=datetime.datetime.utcnow)

    meta = {
        "collection": "sesiones_usuario",
        "indexes": [
            {"fields": ["jti"], "unique": True},
            {"fields": ["usuario_id", "revocada"]},
            {"fields": ["expira_en"], "expireAfterSeconds": 0},
        ],
    }

    def __str__(self):
        estado = "REVOCADA" if self.revocada else "ACTIVA"
        return f"{self.username} ({self.jti[:8]}...) - {estado}"

class TokenBlacklist(Document):
    jti = StringField(required=True, unique=True)
    token_type = StringField(default="access", choices=("access", "refresh"))
    username = StringField(default="")
    revoked_at = DateTimeField(default=lambda: datetime.datetime.now(datetime.timezone.utc))
    expires_at = DateTimeField(required=True)

    meta = {
        "collection": "token_blacklist",
        "indexes": [
            "jti",
            {
                "fields": ["expires_at"],
                "expireAfterSeconds": 0,
            },
        ],
    }


def build_access_payload(username: str, role: str, ttl_seconds: int = 900) -> dict:
    now = datetime.datetime.now(datetime.timezone.utc)
    return {
        "sub": username,
        "username": username,
        "role": role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + datetime.timedelta(seconds=ttl_seconds)).timestamp()),
    }


def _token_id(payload: dict, raw_token: str) -> str:
    jti = payload.get("jti")
    return str(jti) if jti else "sha256:" + hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def blacklist_token(raw_token: str, token_type: str = "access", username: str = "") -> None:
    if not raw_token:
        return
    try:
        payload = jwt.decode(
            raw_token,
            settings.SECRET_KEY,
            algorithms=["HS256"],
            options={"verify_exp": False},
        )
    except jwt.InvalidTokenError:
        return

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    exp_ts = payload.get("exp")
    expires_at = (
        datetime.datetime.fromtimestamp(int(exp_ts), tz=datetime.timezone.utc)
        if exp_ts
        else now_utc + datetime.timedelta(minutes=15)
    )
    if expires_at <= now_utc:
        return

    TokenBlacklist.objects(jti=_token_id(payload, raw_token)).update_one(
        set__token_type=token_type,
        set__username=payload.get("username") or username,
        set__revoked_at=now_utc,
        set__expires_at=expires_at,
        upsert=True,
    )


def is_token_blacklisted(payload: dict, raw_token: str) -> bool:
    return TokenBlacklist.objects(jti=_token_id(payload, raw_token)).first() is not None