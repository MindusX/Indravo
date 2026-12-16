# Indravo (Indpns)

Chat, projets, code, artéfacts, paramètres, discussion privée, mémoire manuelle,
connexion e-mail et Google, application installable (PWA). Français, anglais, espagnol.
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

## Connexion Google
1. Google Cloud Console : créer un écran de consentement OAuth, puis un identifiant
   « ID client OAuth » de type application Web.
2. URI de redirection autorisé : https://indravo.indpns.com/connexion/google/retour/
3. Renseigner GOOGLE_CLIENT_ID et GOOGLE_CLIENT_SECRET sur Render.
Sans ces variables, le bouton Google reste désactivé.
Un compte e-mail n'est lié automatiquement que si son adresse a été confirmée par code.
Sinon l'utilisateur se connecte puis choisit « Lier mon compte Google » dans Paramètres > Compte.

## Paiements Tranzak
Créer chez Tranzak un « Website » propre à Indravo (ne pas réutiliser celui de Mindus Forge).
- Callback URL : https://indravo.indpns.com/api/webhooks/tranzak
- Return URL : https://indravo.indpns.com/payment/pending
Commencer avec une clé tk_test_. Attention : en mode test, les cartes de test activent
réellement le forfait dans Indravo. Ne pas ouvrir au public avec une clé de test.

## E-mails
Brevo : valider une adresse expéditeur, créer une clé API, renseigner BREVO_API_KEY et
MAIL_FROM. Render bloque les ports SMTP sur les services gratuits : préférer Brevo ou Resend.

## Pas encore inclus
Blocage des essais répétés de mot de passe, PDF et images,
recherche web, exécution de code, connecteurs réels (affichés « Bientôt »),
renouvellement automatique, mode vocal en conversation, Indpns Auth. Les conditions et la politique d'utilisation sont
des textes courts à faire relire avant l'ouverture au public.

## Forfaits (version 7)
Gratuit, Pro (mensuel ou annuel), Max et Ultra, avec limites sur 5 heures et par semaine
(voir `.env.example`). Les anciennes variables DAILY_LIMIT, PRO_DAILY_LIMIT et MAX_DAILY_LIMIT
ne sont plus utilisées.

## Fichiers PDF et ZIP
Créés à la demande par `chat/files.py` (reportlab) ; rien n'est stocké. Les PDF ne gèrent que
l'alphabet latin (pas d'emojis ni d'arabe ou de chinois).

## Fichiers, images, vidéos et voix (version 8)
- Lus : texte et code, PDF avec texte, Word, Excel, PowerPoint, OpenDocument, ZIP.
- Images : modèle `LLM_VISION_MODEL`. Vidéos : 2 images extraites par le navigateur + transcription.
- Audio et messages vocaux : transcription (25 Mo maximum).
- Non lus : RAR, 7z, anciens .doc/.xls/.ppt, PDF scannés, programmes binaires.
