import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Crée l'administrateur à partir des variables d'environnement."

    def handle(self, *args, **options):
        name, password = os.getenv("ADMIN_USERNAME"), os.getenv("ADMIN_PASSWORD")
        if name and password and not User.objects.filter(username=name).exists():
            User.objects.create_superuser(name, password=password)
            self.stdout.write("Administrateur créé.")
