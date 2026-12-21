import datetime
from functools import wraps
import jwt
from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse
from .models import SesionUsuario


def requiere_sesion_html(login_url=None):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            cookie_name = getattr(settings, "REFRESH_COOKIE_NAME", "nuam_refresh_token")
            token = (request.COOKIES.get(cookie_name) or "").strip()
            if not token:
                target = login_url or reverse("api_login")
                return redirect(f"{target}?next={request.path}")

            try:
                claims = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
            except jwt.PyJWTError:
                target = login_url or reverse("api_login")
                return redirect(f"{target}?next={request.path}")

            jti = claims.get("jti")
            sesion = SesionUsuario.objects(jti=jti, revocada=False).first() if jti else None
            if not sesion or sesion.expira_en <= datetime.datetime.utcnow():
                target = login_url or reverse("api_login")
                return redirect(f"{target}?next={request.path}")

            request.sesion_usuario = sesion
            return view_func(request, *args, **kwargs)

        return _wrapped_view

    return decorator