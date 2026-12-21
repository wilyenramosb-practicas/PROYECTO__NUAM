from django.contrib import admin
from django.urls import path
from tributario.views import (
    LoginApiView,
    LogoutApiView,
    RefreshTokenApiView,
    RegistrarUsuarioApiView,
    AdminUserDetailView,
    CalificacionApiView,
    DetalleCalificacionApiView,
    BitacoraAuditoriaView,
)
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/login/', LoginApiView.as_view(), name='api_login'),
    path('api/logout/', LogoutApiView.as_view(), name='api-logout'),
    path('api/token/refresh/', RefreshTokenApiView.as_view(), name='api_token_refresh'),
    path('api/usuarios/', RegistrarUsuarioApiView.as_view(), name='api_usuarios'),
    path('api/usuarios/<str:id>/', AdminUserDetailView.as_view(), name='api_usuario_detalle'),
    path('api/calificaciones/', CalificacionApiView.as_view(), name='api_calificaciones'),
    path('api/calificaciones/<str:id>/', DetalleCalificacionApiView.as_view(), name='api_calificacion_detalle'),
    path('api/auditoria/', BitacoraAuditoriaView.as_view(), name='api_auditoria'),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
]