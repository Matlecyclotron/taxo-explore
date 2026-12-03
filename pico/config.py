# Configuration de l'ecran "Espece du jour".
# Ne pas ecrire le vrai mot de passe ici : creer pico/config_local.py
# (non versionne) avec WIFI_SSID et WIFI_PASSWORD, et le copier sur le Pico.

# --- Wi-Fi -------------------------------------------------------------
# Le plus simple : laisser ces valeurs et passer par le portail de
# configuration (le cadre cree le reseau PORTAIL_NOM, voir portail.py) ; les
# identifiants choisis sont alors enregistres dans /wifi.txt sur le Pico et
# passent avant ceux-ci.
WIFI_SSID = "MON_WIFI"
WIFI_PASSWORD = "MON_MOT_DE_PASSE"

# --- Portail de configuration -------------------------------------------
# Reseau cree par le cadre quand il ne peut pas se connecter (ou si l'on
# maintient le bouton E au demarrage). Mot de passe : 8 caracteres au moins,
# affiche a l'ecran.
PORTAIL_NOM = "TaxoExplore-Setup"
PORTAIL_MOT_DE_PASSE = "especes1"
PORTAIL_DELAI_MIN = 10      # sans reponse, on reessaie la box (coupure de courant)

# --- Heure locale ------------------------------------------------------
# L'heure vient de NTP (UTC). France : UTC+1, heure d'ete UE.
UTC_OFFSET = 1
EU_DST = True

# --- Rafraichissement --------------------------------------------------
# Heure locale (0-23) du changement d'espece, une fois par jour.
HEURE_RAFRAICHISSEMENT = 6

try:
    from config_local import *  # noqa: F401,F403
except ImportError:
    pass
