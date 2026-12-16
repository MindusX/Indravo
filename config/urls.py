from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from chat import auth, tranzak, verify, views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("connexion/", auth_views.LoginView.as_view(
        authentication_form=auth.EmailLoginForm, redirect_authenticated_user=True), name="login"),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="logout"),
    path("inscription/", views.signup, name="signup"),
    path("inscription/code/", verify.verify_code, name="verify_code"),
    path("forfaits/", tranzak.plans, name="plans"),
    path("forfaits/payer/", tranzak.checkout, name="checkout"),
    path("forfaits/paiement/<str:reference>/", tranzak.pay, name="pay"),
    path("forfaits/etat/<str:reference>/", tranzak.payment_status, name="payment_status"),
    # sans « / » final : adresses à saisir telles quelles chez Tranzak
    path("payment/pending", tranzak.payment_return, name="payment_return"),
    path("api/webhooks/tranzak", tranzak.webhook, name="tranzak_webhook"),
    path("connexion/google/", auth.google_start, name="google_start"),
    path("connexion/google/retour/", auth.google_callback, name="google_callback"),
    path("mot-de-passe/", auth_views.PasswordResetView.as_view(), name="password_reset"),
    path("mot-de-passe/envoye/", auth_views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path("mot-de-passe/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("mot-de-passe/termine/", auth_views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("health/", views.health),
    path("", views.home, name="home"),
    path("c/<int:pk>/", views.home, name="conversation"),
    path("c/<int:pk>/supprimer/", views.delete, name="delete"),
    path("c/<int:pk>/renommer/", views.rename, name="rename"),
    path("envoyer/", views.send, name="send"),
    path("lire/", views.read_upload, name="read_upload"),
    path("fichiers/", views.download_file, name="download_file"),
    path("c/<int:pk>/titre/", views.make_conversation_title, name="make_title"),
    path("discussions/", views.chats, name="chats"),
    path("projets/", views.projects, name="projects"),
    path("projets/<int:pk>/", views.project_detail, name="project"),
    path("code/", views.code_page, name="code"),
    path("artefacts/", views.artifacts, name="artifacts"),
    path("connecteurs/", views.connectors, name="connectors"),
    path("parametres/", views.settings_home, name="settings"),
    path("parametres/export/", views.export, name="export"),
    path("parametres/<slug:section>/", views.settings_section, name="settings_section"),
    path("legal/<slug:page>/", views.legal, name="legal"),
    path("confidentialite/", views.privacy, name="privacy"),
    path("aide/", views.help_page, name="help"),
    path("etat-api/", views.api_status, name="status"),
    path("telecharger/", views.download, name="download"),
    path("hors-ligne/", views.offline, name="offline"),
    path("sw.js", views.service_worker),
]
