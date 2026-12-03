# Ecran "Espece du jour" - Inky Frame 7.3" (Pico W), sur secteur.
#
# Demarrage : Wi-Fi -> heure NTP -> Wi-Fi coupe. Si le Wi-Fi n'est pas
# configure ou ne repond pas (ou si le bouton E est maintenu), portail de
# configuration (portail.py), puis redemarrage.
# Boucle : carte SD -> espece du jour -> dessin -> attente jusqu'au lendemain
# a HEURE_RAFRAICHISSEMENT (heure locale), avec remise a l'heure NTP.

import gc
import time

import machine

import config
import dates
import espece
import layout
import net
import portail
import sd
from picographics import PicoGraphics, DISPLAY_INKY_FRAME_7 as DISPLAY

try:
    import inky_frame
    led = inky_frame.led_busy
    bouton_config = inky_frame.button_e
except (ImportError, AttributeError):
    led = bouton_config = None

display = PicoGraphics(DISPLAY)
display.set_font("bitmap8")

REESSAI_MIN = 15


def identifiants():
    """(ssid, mdp) : ceux du portail (/wifi.txt), sinon ceux de config.py."""
    ids = portail.lire_identifiants()
    if ids:
        return ids
    if config.WIFI_SSID and config.WIFI_SSID != "MON_WIFI":
        return config.WIFI_SSID, config.WIFI_PASSWORD
    return None


def configurer(erreur=None):
    """Affiche les instructions, sert le portail, puis redemarre le Pico."""
    layout.draw_portail(display, config.PORTAIL_NOM, config.PORTAIL_MOT_DE_PASSE,
                        portail.IP, erreur, config.PORTAIL_DELAI_MIN)
    display.update()
    portail.lancer(config.PORTAIL_NOM, config.PORTAIL_MOT_DE_PASSE,
                   erreur=erreur, delai_s=config.PORTAIL_DELAI_MIN * 60)
    machine.reset()                 # identifiants enregistres, ou delai ecoule


def mettre_a_l_heure(au_demarrage):
    """NTP. Au demarrage, un echec de Wi-Fi ouvre le portail ; ensuite on
    garde simplement l'horloge interne (box eteinte, coupure...)."""
    ids = identifiants()
    if ids is None:
        configurer()
    try:
        net.connect(ids[0], ids[1])
    except OSError:
        if au_demarrage:
            configurer("Connexion impossible a %s : verifiez le mot de passe." % ids[0])
        return False
    try:
        net.sync_time()
        return True
    except OSError:
        if au_demarrage:
            raise
        return False
    finally:
        net.disconnect()


def maintenant():
    return dates.local_now(net.utc_now(), config.UTC_OFFSET, config.EU_DST)


def afficher():
    import jpegdec
    y, m, d, h, mi = maintenant()
    gc.collect()
    sd.monter()
    numero, fiche, jpg = espece.espece_du_jour(y, m, d)
    print("Espece %d : %s" % (numero, fiche.get("nom")))
    layout.draw_screen(display, fiche, jpegdec.JPEG(display), jpg, (y, m, d))
    gc.collect()
    display.update()                # ~30-40 s sur l'ecran 7 couleurs


def secondes_avant(heure_cible):
    """Secondes jusqu'a la prochaine `heure_cible` locale (au moins 1 minute)."""
    y, m, d, h, mi = maintenant()
    s = ((heure_cible - h) * 60 - mi) * 60
    while s < 60:
        s += 86400
    return s


def main():
    if bouton_config and bouton_config.read():
        portail.oublier()
        configurer()
    mettre_a_l_heure(au_demarrage=True)
    while True:
        if led:
            led.on()
        try:
            afficher()
            attente = secondes_avant(config.HEURE_RAFRAICHISSEMENT)
        except Exception as e:      # on garde l'ancien affichage + bandeau
            print("Erreur :", e)
            try:
                layout.draw_error(display, "Erreur : %s" % e)
                display.update()
            except Exception:
                pass
            attente = REESSAI_MIN * 60
        if led:
            led.off()
        gc.collect()
        time.sleep(attente)
        mettre_a_l_heure(au_demarrage=False)


main()
