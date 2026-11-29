"""Textes envoyés par le serveur (e-mails, notifications) dans la langue du compte : fr (défaut) ou en."""
from __future__ import annotations

LANGS = ("fr", "en")

MAIL = {
    "password_reset": {
        "fr": ("CandiPilot : réinitialiser ton mot de passe",
               "Tu as demandé à changer ton mot de passe CandiPilot. Ce lien est valable 1 heure et ne sert qu'une fois. "
               "Si tu n'es pas à l'origine de cette demande, ignore ce message : ton mot de passe reste inchangé."),
        "en": ("CandiPilot: reset your password",
               "You asked to change your CandiPilot password. This link is valid for 1 hour and works only once. "
               "If you did not make this request, ignore this message: your password stays the same."),
    },
    "verify_email": {
        "fr": ("CandiPilot : confirme ton adresse e-mail",
               "Confirme que cette adresse est bien la tienne : c'est là que CandiPilot t'envoie les alertes et les liens "
               "de mot de passe. Le lien est valable 48 heures."),
        "en": ("CandiPilot: confirm your email address",
               "Confirm that this address is yours: CandiPilot sends your alerts and password links here. "
               "The link is valid for 48 hours."),
    },
}


def lang_of(user) -> str:
    return user.lang if getattr(user, "lang", "") in LANGS else "fr"


def mail(key: str, user) -> tuple[str, str]:
    return MAIL[key][lang_of(user)]


def pick(user, fr: str, en: str) -> str:
    return en if lang_of(user) == "en" else fr
