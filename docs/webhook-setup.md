# Brancher le webhook Meta (a faire dans l'app Meta, 3 minutes)

Une fois le bot deploye, tu recois une URL de callback (ex: https://wa-shop-bot.onrender.com/webhook) et un "verify token".

1. Ouvre https://developers.facebook.com -> ton app "WhatsApp Shop Bot".
2. Menu gauche: WhatsApp -> Configuration.
3. Dans "Webhook", clique Modifier (Edit).
4. Callback URL: colle l'URL recue. Verify token: colle le verify token recu. Clique "Verifier et enregistrer".
5. Dans "Champs du webhook" (Webhook fields), a cote de "messages", clique S'abonner (Subscribe).
6. Teste: envoie "salam" au numero de test depuis ton WhatsApp. Le bot doit repondre.
