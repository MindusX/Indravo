from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from chat import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("connexion/", auth_views.LoginView.as_view(), name="login"),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="logout"),
    path("inscription/", views.signup, name="signup"),
    path("confidentialite/", views.privacy, name="privacy"),
    path("health/", views.health),
    path("", views.home, name="home"),
    path("c/<int:pk>/", views.home, name="conversation"),
    path("c/<int:pk>/supprimer/", views.delete, name="delete"),
    path("envoyer/", views.send, name="send"),
    path("discussions/", views.chats, name="chats"),
    path("c/<int:pk>/renommer/", views.rename, name="rename"),
    path("projets/", views.projects, name="projects"),
    path("projets/<int:pk>/", views.project_detail, name="project"),
    path("creations/", views.creations, name="creations"),
    path("parametres/", views.settings_page, name="settings"),
    path("parametres/export/", views.export, name="export"),
    path("utilisation/", views.usage, name="usage"),
    path("aide/", views.help_page, name="help"),
    path("etat-api/", views.api_status, name="status"),
]
