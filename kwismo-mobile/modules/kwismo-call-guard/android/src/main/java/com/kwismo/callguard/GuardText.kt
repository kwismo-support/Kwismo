package com.kwismo.callguard

import android.content.Context

/** Native texts (the overlay/notifications must work without the JS runtime). FR + EN. */
class GuardText(ctx: Context) {
  private val fr = GuardStore.lang(ctx) == "fr"

  val suspectTitle get() = if (fr) "Appel suspect" else "Suspicious call"
  fun suspectBody(n: String, reports: Int) =
    if (fr) "Le numéro $n a fait l'objet de signalements${if (reports > 0) " ($reports)" else ""}. Soyez très vigilant : ne communiquez ni code, ni mot de passe, ni informations bancaires."
    else "The number $n has been reported${if (reports > 0) " ($reports times)" else ""}. Be very careful: never share codes, passwords or banking details."

  val endedTitle get() = if (fr) "Appel terminé" else "Call ended"
  fun endedBody(n: String) =
    if (fr) "Vous venez d'avoir un appel avec $n. Ce numéro vous a-t-il paru suspect ?"
    else "You just had a call with $n. Did this number seem suspicious to you?"
  fun endedSuspectBody(n: String) =
    if (fr) "L'appel avec $n venait d'un numéro déjà signalé. Avez-vous subi une tentative d'arnaque ?"
    else "The call with $n came from a number already reported. Did you face a scam attempt?"

  val report get() = if (fr) "Signaler" else "Report"
  val allGood get() = if (fr) "Tout va bien" else "All good"
  val close get() = if (fr) "Fermer" else "Close"
  val openApp get() = if (fr) "Ouvrir Kwismo" else "Open Kwismo"
  val channelName get() = if (fr) "Protection des appels" else "Call protection"
  val testNumberLabel get() = if (fr) "Test Kwismo" else "Kwismo test"

  val linkDangerTitle get() = if (fr) "Lien dangereux détecté" else "Dangerous link detected"
  val linkSensitiveTitle get() = if (fr) "Lien sensible" else "Sensitive link"
  val linkDangerBody get() =
    if (fr) "Kwismo a bloqué ce lien car il présente de forts signes d'arnaque ou d'hameçonnage. Il pourrait chercher à voler vos codes, vos mots de passe ou votre argent."
    else "Kwismo blocked this link because it shows strong signs of a scam or phishing. It may try to steal your codes, passwords or money."
  val linkSensitiveBody get() =
    if (fr) "Ce lien présente des signes inhabituels. Ne saisissez aucun code, mot de passe ni information bancaire si vous n'êtes pas certain de sa provenance."
    else "This link shows unusual signs. Do not enter any code, password or banking detail unless you are sure where it comes from."
  val linkSite get() = if (fr) "Site concerné" else "Website"
  val linkBack get() = if (fr) "Revenir en lieu sûr" else "Back to safety"
  val linkContinue get() = if (fr) "Continuer quand même" else "Continue anyway"
  val linkNote get() = if (fr) "Kwismo ne peut pas garantir qu'un lien est dangereux : la décision vous appartient." else "Kwismo cannot be certain a link is dangerous: the decision is yours."
  val linkChannel get() = if (fr) "Protection des liens" else "Link protection"
  val linkBlockedNotif get() = if (fr) "Lien dangereux bloqué" else "Dangerous link blocked"
}
