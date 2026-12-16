from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from .llm import parse_stream
from .models import Conversation


class ChatTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ana", password="Mot-de-passe-solide-1")

    def test_parse_stream(self):
        lines = [b'data: {"choices":[{"delta":{"content":"Salut"}}]}\n', b"\n", b"data: [DONE]\n"]
        self.assertEqual(list(parse_stream(lines)), ["Salut"])

    def test_send_saves_messages(self):
        self.client.force_login(self.user)
        with patch("chat.views.stream_reply", return_value=iter(["Bon", "jour"])):
            response = self.client.post("/envoyer/", {"message": "Salut"}, secure=True)
            self.assertEqual(b"".join(response.streaming_content), b"Bonjour")
        self.assertEqual(Conversation.objects.get().messages.count(), 2)

    def test_other_user_cannot_read(self):
        other = User.objects.create_user("bob")
        conversation = Conversation.objects.create(user=other, title="privé")
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(f"/c/{conversation.pk}/", secure=True).status_code, 404)

    def test_pages_in_each_language(self):
        User.objects.filter(pk=self.user.pk).update(is_superuser=True)
        self.client.force_login(User.objects.get(pk=self.user.pk))
        sections = ["compte", "facturation", "apparence", "indravo", "capacites",
                    "notifications", "confidentialite", "bien-etre", "application", "voix"]
        urls = ["/", "/?prive=1", "/discussions/", "/projets/", "/code/", "/artefacts/", "/connecteurs/",
                "/parametres/", "/aide/", "/confidentialite/", "/etat-api/", "/telecharger/",
                "/hors-ligne/", "/legal/conditions/", "/sw.js"]
        urls += [f"/parametres/{s}/" for s in sections]
        for lang in ("fr", "en", "es"):
            self.client.cookies["lang"] = lang
            for url in urls:
                self.assertEqual(self.client.get(url, secure=True).status_code, 200, url)

    def test_signup_with_email_then_login(self):
        data = {"username": "Lea@Example.com", "password1": "Mot-de-passe-solide-1", "password2": "Mot-de-passe-solide-1"}
        self.assertEqual(self.client.post("/inscription/", data, secure=True).status_code, 302)
        self.assertTrue(User.objects.filter(username="lea@example.com").exists())
        self.client.logout()
        login = {"username": "LEA@example.com", "password": "Mot-de-passe-solide-1"}
        self.assertEqual(self.client.post("/connexion/", login, secure=True).status_code, 302)

    def test_anonymous_pages(self):
        for url in ("/connexion/", "/inscription/", "/telecharger/", "/mot-de-passe/", "/confidentialite/"):
            self.assertEqual(self.client.get(url, secure=True).status_code, 200, url)

    @override_settings(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="secret")
    def test_google_never_takes_over_email_account(self):
        User.objects.create_user("zoe@example.com", "zoe@example.com", "Mot-de-passe-solide-1")
        session = self.client.session
        session["google_state"] = "abc"
        session.save()
        info = {"sub": "1", "email": "zoe@example.com", "email_verified": True}
        with patch("chat.auth.fetch_google_user", return_value=info):
            self.client.get("/connexion/google/retour/?state=abc&code=x", secure=True)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_incognito_saves_nothing(self):
        self.client.force_login(self.user)
        with patch("chat.views.stream_reply", return_value=iter(["ok"])):
            response = self.client.post("/envoyer/", {"message": "secret", "incognito": "1", "history": "[]"}, secure=True)
            self.assertEqual(b"".join(response.streaming_content), b"ok")
        self.assertEqual(Conversation.objects.count(), 0)

    def test_regenerate_replaces_reply(self):
        self.client.force_login(self.user)
        conversation = Conversation.objects.create(user=self.user, title="x")
        conversation.messages.create(role="user", content="Salut")
        conversation.messages.create(role="assistant", content="ancienne")
        with patch("chat.views.stream_reply", return_value=iter(["nouvelle"])):
            response = self.client.post("/envoyer/", {"conversation": conversation.pk, "regenerate": "1"}, secure=True)
            b"".join(response.streaming_content)
        self.assertEqual([m.content for m in conversation.messages.all()], ["Salut", "nouvelle"])

    @override_settings(DAILY_LIMIT=0)
    def test_quota(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.post("/envoyer/", {"message": "x"}, secure=True).status_code, 429)
