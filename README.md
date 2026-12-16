# Indravo (Indpns)

Chat, discussions, projets, créations, paramètres, utilisation, aide. Français, anglais, espagnol.
L'administrateur voit l'API utilisée sur /etat-api/.
Django + Neon (PostgreSQL) + Docker + Render.

## Déployer
1. Sur Neon, créer un projet et copier l'URL de connexion.
2. Mettre ce dossier dans un dépôt GitHub privé.
3. Sur Render : New > Blueprint, choisir le dépôt (render.yaml est lu automatiquement).
4. Remplir les variables (voir .env.example). Ne jamais mettre les clés dans le code.
5. Dans le service : Settings > Custom Domains, ajouter indravo.indpns.com,
   puis créer chez votre registraire l'enregistrement CNAME indiqué par Render.

Administration : /admin/

## Tester en local (avec Docker)
    cp .env.example .env    # remplir, et mettre DEBUG=1
    docker build -t indravo .
    docker run --env-file .env -p 10000:10000 indravo

Tests : `DEBUG=1 python manage.py test`

## Passer à votre modèle
Servir le modèle avec une API compatible (vLLM), puis changer LLM_API_URL,
LLM_API_KEY et LLM_MODEL. Mettre alors à jour la consigne dans chat/llm.py
et les textes de confidentialité dans chat/i18n.py.

## Pas encore inclus
Fichiers, recherche web, exécution de code, mémoire, connecteurs, paiements,
Indpns Auth, réinitialisation du mot de passe, protection contre les essais
répétés de mot de passe.
