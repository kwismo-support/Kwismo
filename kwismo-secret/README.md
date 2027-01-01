# kwismo-secret

Fichiers Firebase du projet `kwismo-app`.

| Fichier | Contenu | Versionné ? |
| - | - | - |
| `firebase/google-services.production.json` | application `com.kwismo.mobile` | oui (config client, non secrète) |
| `firebase/google-services.staging.json` | applications `com.kwismo.mobile` + `.staging` | oui (config client, non secrète) |
| `firebase/firebase-service-account_kwismo-app.json` | **clé privée** du compte de service (FCM V1) | **NON** tant que le dépôt est public |

Le build mobile utilise `kwismo-mobile/google-services.json` (copie de la version « staging », qui contient les deux applications).
La clé privée se téléverse dans Expo (Credentials > Android > FCM V1 service account key), elle n'a pas besoin d'être dans le dépôt.

Si le dépôt GitHub devient privé : `git add -f kwismo-secret/firebase/firebase-service-account_kwismo-app.json`.
