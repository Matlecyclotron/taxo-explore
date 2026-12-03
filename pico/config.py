# Configuration de l'ecran "Espece du jour".
# Ne pas ecrire le vrai mot de passe ici : creer pico/config_local.py
# (non versionne) avec WIFI_SSID et WIFI_PASSWORD, et le copier sur le Pico.

# --- Wi-Fi -------------------------------------------------------------
WIFI_SSID = "MON_WIFI"
WIFI_PASSWORD = "MON_MOT_DE_PASSE"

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
