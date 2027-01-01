# Justifications Play Store / App Store (Kwismo)

## 1. SMS (READ_SMS, RECEIVE_SMS, SEND_SMS) — non actif pour l'instant
Les permissions restent déclarées dans `app.json`. La demande à l'exécution est désactivée
(`SMS_PROTECTION_ENABLED = false` dans `permissionManager.ts`) tant que le modèle SMS n'est pas entraîné.

**Déclaration Play Console (EN)**
Kwismo is an anti-fraud app. Core feature: detect scam SMS (fake money-received messages, phishing links)
and warn the user. The app reads incoming SMS locally to classify them; only text flagged as suspicious,
with phone numbers and amounts masked, is sent for analysis. Kwismo never sells or shares SMS content.
The message is shown as "this message looks like a scam"; a sender is never accused.

**Déclaration (FR)** Kwismo est une application anti-arnaque. Fonction principale : détecter les SMS frauduleux
(faux transferts d'argent, liens d'hameçonnage) et alerter l'utilisateur. Les SMS sont lus localement ;
seuls les textes suspects, numéros et montants masqués, sont envoyés à l'analyse. Aucune revente ni partage.

**Divulgation visible in-app (avant la demande)** : « Kwismo lit vos SMS entrants pour repérer les messages
d'arnaque. Le contenu n'est ni vendu ni partagé ; seuls les messages suspects, masqués, sont analysés. »
Boutons : Accepter / Refuser (refuser = l'app fonctionne sans cette protection).

**Remarque** : Google Play limite READ/RECEIVE_SMS aux applications gestionnaires SMS par défaut ou
relevant d'une exception ; prévoir le formulaire de déclaration et une vidéo de démonstration. Si refusé,
retirer ces permissions du build Play (garder une variante).

**iOS** : impossible de lire les SMS. Seule voie : extension « Message Filter » (à faire plus tard).
Ne déclarer aucune fonction SMS dans la fiche App Store avant.

## 2. Protection des liens (navigateur)
- Aucune permission dangereuse. Kwismo propose d'être navigateur par défaut (choix de l'utilisateur, RoleManager).
- Les liens sûrs/inconnus sont transmis immédiatement au vrai navigateur ; en cas de panne : ouverture normale.
- Données envoyées : `schéma://domaine/chemin` uniquement (paramètres et fragments supprimés), jamais
  l'historique. Le lien est analysé, non conservé avec l'identité.
- Le choix final appartient à l'utilisateur : « Revenir en lieu sûr » / « Continuer quand même ».
- Texte fiche (Data Safety) : collecte « URL visitées partielles », finalité sécurité/anti-fraude, non partagé,
  chiffré en transit, suppression sur demande.

## 3. Journal d'appels / téléphone
Usage : identifier les numéros entrants et afficher l'alerte post-appel. Déclarer la fonction principale
« identification d'appelant et anti-arnaque » dans le formulaire des permissions sensibles.

## 4. App Store — privacy labels
Identifiants (compte), contacts (optionnel), coordonnées, usage pour sécurité ; pas de suivi publicitaire.
Note relecteur : compte de test fourni ; paiement via page d'hébergement sécurisée (voir règle 3.1.1).
