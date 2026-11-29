from django.contrib import admin
from django.urls import path
from tributario.views import (
    LoginApiView,
    LogoutApiView,
    RegistrarUsuarioApiView, 
    AdminUserDetailView,
    CalificacionApiView,
    DetalleCalificacionApiView,
    BitacoraAuditoriaView
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/login/', LoginApiView.as_view(), name='api_login'),
    path("api/logout/", LogoutApiView.as_view(), name="api-logout"),
    path('api/usuarios/', RegistrarUsuarioApiView.as_view(), name='api_usuarios'),
    path('api/usuarios/<str:pk>/', AdminUserDetailView.as_view(), name='api_usuario_detalle'), # <--- Asegúrate de que sea <str:pk>
    path('api/calificaciones/', CalificacionApiView.as_view(), name='api_calificaciones'),
    path('api/calificaciones/<str:id>/', DetalleCalificacionApiView.as_view(), name='api_calificacion_detalle'),
    path('api/auditoria/', BitacoraAuditoriaView.as_view(), name='api_auditoria'),
]