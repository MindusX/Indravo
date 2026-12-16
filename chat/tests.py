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
        for lang in ("fr", "en", "es"):
            self.client.cookies["lang"] = lang
            for url in ("/", "/discussions/", "/projets/", "/creations/", "/parametres/",
                        "/utilisation/", "/aide/", "/confidentialite/", "/etat-api/"):
                self.assertEqual(self.client.get(url, secure=True).status_code, 200, url)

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
