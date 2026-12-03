# Portail captif de configuration du Wi-Fi (Pico W, MicroPython).
#
# Si le cadre ne peut pas se connecter, il cree son propre reseau Wi-Fi
# (point d'acces protege par un mot de passe affiche a l'ecran). Un telephone
# qui s'y connecte ouvre tout seul la page de configuration : un faux serveur
# DNS renvoie toutes les adresses vers le Pico, et toute page demandee est
# redirigee vers le formulaire. On choisit sa box, on tape le mot de passe ;
# les identifiants sont enregistres dans /wifi.txt (memoire flash du Pico)
# et l'appelant redemarre le Pico.
#
# Module commun a taxo-explore et astro-weather-hub (il n'importe rien du
# projet) : garder les deux copies identiques.
# Textes de la page avec accents (le telephone les affiche, pas l'ecran
# e-ink). Aucune bibliotheque externe ; teste aussi sous CPython (pc/test_portail.py),
# avec un faux module `network`.

import select
import socket
import time

import network

FICHIER = "/wifi.txt"
IP = "192.168.4.1"          # adresse du Pico en point d'acces (defaut MicroPython)


# ------------------------------------------------------------ identifiants

def lire_identifiants(fichier=None):
    """(ssid, mot_de_passe) enregistres par le portail, ou None."""
    fichier = fichier or FICHIER
    ssid = mdp = None
    try:
        with open(fichier) as f:
            for ligne in f:
                ligne = ligne.rstrip("\r\n")
                i = ligne.find("=")
                if i > 0 and ligne[:i] == "ssid":
                    ssid = ligne[i + 1:]
                elif i > 0 and ligne[:i] == "mot_de_passe":
                    mdp = ligne[i + 1:]
    except OSError:
        return None
    return (ssid, mdp or "") if ssid else None


def enregistrer(ssid, mdp, fichier=None):
    with open(fichier or FICHIER, "w") as f:
        f.write("ssid=%s\nmot_de_passe=%s\n" % (ssid, mdp))


def oublier(fichier=None):
    import os
    try:
        os.remove(fichier or FICHIER)
    except OSError:
        pass


# ------------------------------------------------------------ reseaux visibles

def scanner():
    """Noms des reseaux Wi-Fi visibles, du plus fort au plus faible, sans doublon."""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    try:
        trouves = wlan.scan()      # (ssid, bssid, canal, RSSI, securite, cache)
    except OSError:
        trouves = []
    meilleurs = {}
    for r in trouves:
        try:
            nom = r[0].decode("utf-8")
        except (UnicodeError, AttributeError):
            continue
        if nom and (nom not in meilleurs or r[3] > meilleurs[nom]):
            meilleurs[nom] = r[3]
    return sorted(meilleurs, key=lambda n: -meilleurs[n])


# ------------------------------------------------------------ HTTP

def decoder_url(s):
    """'mot+de%20passe' -> 'mot de passe' (formulaire HTML, UTF-8)."""
    s = s.replace("+", " ")
    octets = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == "%" and i + 2 < len(s):
            try:
                octets.append(int(s[i + 1:i + 3], 16))
                i += 3
                continue
            except ValueError:
                pass
        octets.extend(c.encode("utf-8"))
        i += 1
    return bytes(octets).decode("utf-8")


def lire_formulaire(corps):
    """'ssid=Box&autre=&mdp=abc' -> {'ssid': 'Box', 'autre': '', 'mdp': 'abc'}"""
    champs = {}
    for paire in corps.split("&"):
        if "=" in paire:
            k, v = paire.split("=", 1)
            champs[decoder_url(k)] = decoder_url(v)
    return champs


def echapper(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


STYLE = ("body{font-family:sans-serif;max-width:28em;margin:1em auto;padding:0 1em;"
         "background:#111;color:#eee}h1{font-size:1.3em}label{display:block;"
         "padding:.4em 0}input[type=text],input[type=password]{width:100%;"
         "padding:.5em;font-size:1em;box-sizing:border-box}button{margin-top:1em;"
         "padding:.7em 1.5em;font-size:1em}.err{background:#a33;padding:.6em}")


def page_formulaire(titre, reseaux, erreur=None):
    l = ["<!DOCTYPE html><html><head><meta charset='utf-8'>",
         "<meta name='viewport' content='width=device-width,initial-scale=1'>",
         "<title>%s</title><style>%s</style></head><body>" % (echapper(titre), STYLE),
         "<h1>%s</h1>" % echapper(titre)]
    if erreur:
        l.append("<p class='err'>%s</p>" % echapper(erreur))
    l.append("<form method='post' action='/enregistrer'><p>Choisissez votre box :</p>")
    for i, nom in enumerate(reseaux):
        l.append("<label><input type='radio' name='ssid' value='%s'%s> %s</label>"
                 % (echapper(nom), " checked" if i == 0 else "", echapper(nom)))
    l.append("<label>Autre réseau (nom exact) :"
             "<input type='text' name='autre' autocapitalize='none'></label>")
    l.append("<label>Mot de passe du Wi-Fi :"
             "<input type='password' name='mdp' autocapitalize='none'></label>")
    l.append("<button type='submit'>Enregistrer</button></form>")
    l.append("<p><a href='/' style='color:#9cf'>Actualiser la liste</a></p></body></html>")
    return "".join(l)


def page_message(titre, texte):
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>%s</title><style>%s</style></head><body><h1>%s</h1><p>%s</p>"
            "</body></html>" % (echapper(titre), STYLE, echapper(titre), echapper(texte)))


def _repondre(conn, statut, corps="", entetes=""):
    donnees = corps.encode("utf-8")
    conn.send(("HTTP/1.1 %s\r\nContent-Type: text/html; charset=utf-8\r\n"
               "Content-Length: %d\r\nCache-Control: no-store\r\n%s"
               "Connection: close\r\n\r\n" % (statut, len(donnees), entetes)).encode())
    if donnees:
        conn.send(donnees)


def _lire_requete(conn, maximum=4096):
    """-> (methode, chemin, corps) ; corps limite a `maximum` octets."""
    donnees = b""
    while b"\r\n\r\n" not in donnees and len(donnees) < maximum:
        morceau = conn.recv(512)
        if not morceau:
            break
        donnees += morceau
    i = donnees.find(b"\r\n\r\n")
    tete, corps = (donnees, b"") if i < 0 else (donnees[:i], donnees[i + 4:])
    lignes = tete.decode("utf-8").split("\r\n")
    premiere = lignes[0].split(" ")
    longueur = 0
    for l in lignes[1:]:
        if l.lower().startswith("content-length:"):
            try:
                longueur = min(int(l.split(":", 1)[1]), maximum)
            except ValueError:
                pass
    while len(corps) < longueur:
        morceau = conn.recv(512)
        if not morceau:
            break
        corps += morceau
    methode = premiere[0] if premiere else ""
    chemin = premiere[1] if len(premiere) > 1 else "/"
    return methode, chemin, corps.decode("utf-8")


# ------------------------------------------------------------ DNS

def reponse_dns(requete, ip=IP):
    """Reponse a n'importe quelle requete DNS : l'adresse demandee est `ip`."""
    if len(requete) < 12:
        return None
    fin = 12                                   # fin de la question (QNAME + 4)
    while fin < len(requete) and requete[fin] != 0:
        fin += requete[fin] + 1
    fin += 5
    if fin > len(requete):
        return None
    question = requete[12:fin]
    return (requete[:2] + b"\x81\x80" + b"\x00\x01\x00\x01\x00\x00\x00\x00"
            + question + b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04"
            + bytes([int(x) for x in ip.split(".")]))


# ------------------------------------------------------------ point d'acces

def _est(s, sock):
    """poll() rend le socket (MicroPython) ou son numero (CPython)."""
    return s is sock or (isinstance(s, int) and s == sock.fileno())


def demarrer_point_acces(nom, mot_de_passe):
    ap = network.WLAN(network.AP_IF)
    try:
        ap.config(ssid=nom, key=mot_de_passe)
    except (TypeError, ValueError, OSError):
        ap.config(essid=nom, password=mot_de_passe)
    ap.active(True)
    t0 = time.time()
    while not ap.active() and time.time() - t0 < 10:
        time.sleep(0.2)
    return ap


def servir(titre, reseaux, erreur=None, delai_s=600, ip=IP,
           port_http=80, port_dns=53, journal=print):
    """Sert le portail jusqu'a l'envoi du formulaire.

    -> (ssid, mot_de_passe) enregistres, ou None apres `delai_s` secondes sans
    reponse (la box redemarrait peut-etre : l'appelant reessaie alors).
    """
    http = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    http.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    http.bind(("0.0.0.0", port_http))
    http.listen(2)
    dns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dns.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    dns.bind(("0.0.0.0", port_dns))
    attente = select.poll()
    attente.register(http, select.POLLIN)
    attente.register(dns, select.POLLIN)
    accueil = "http://%s/" % ip
    fin = time.time() + delai_s
    try:
        while time.time() < fin:
            for s, _ in attente.poll(1000):
                if _est(s, dns):
                    try:
                        requete, client = dns.recvfrom(512)
                        r = reponse_dns(requete, ip)
                        if r:
                            dns.sendto(r, client)
                    except OSError:
                        pass
                    continue
                try:
                    conn, _ = http.accept()
                except OSError:
                    continue
                try:
                    conn.settimeout(5)
                    methode, chemin, corps = _lire_requete(conn)
                    chemin = chemin.split("?")[0]
                    if methode == "POST" and chemin == "/enregistrer":
                        champs = lire_formulaire(corps)
                        ssid = (champs.get("autre") or "").strip() or champs.get("ssid", "")
                        if not ssid:
                            _repondre(conn, "200 OK", page_formulaire(
                                titre, reseaux, "Choisissez un réseau."))
                            continue
                        enregistrer(ssid, champs.get("mdp", ""))
                        journal("Portail : identifiants enregistres pour %s" % ssid)
                        _repondre(conn, "200 OK", page_message(
                            "C'est enregistré", "Le cadre redémarre et se connecte à "
                            "%s. Si le mot de passe est faux, ce reseau de "
                            "configuration réapparaîtra dans une minute." % ssid))
                        time.sleep(1)
                        return ssid, champs.get("mdp", "")
                    if chemin == "/":
                        _repondre(conn, "200 OK", page_formulaire(titre, reseaux, erreur))
                    else:
                        # Detection de portail des telephones (generate_204,
                        # hotspot-detect.html...) : on renvoie vers le formulaire.
                        _repondre(conn, "302 Found", "", "Location: %s\r\n" % accueil)
                except OSError as e:
                    journal("Portail : %s" % e)
                finally:
                    conn.close()
    finally:
        http.close()
        dns.close()
    return None


def lancer(nom, mot_de_passe, titre="Configuration du Wi-Fi", erreur=None,
           delai_s=600, journal=print):
    """Scan des reseaux, point d'acces `nom`, portail. -> (ssid, mdp) ou None."""
    reseaux = scanner()
    network.WLAN(network.STA_IF).active(False)
    ap = demarrer_point_acces(nom, mot_de_passe)
    try:
        ip = ap.ifconfig()[0]
    except Exception:
        ip = IP
    journal("Portail : reseau %s, page http://%s/" % (nom, ip))
    try:
        return servir(titre, reseaux, erreur, delai_s, ip, journal=journal)
    finally:
        ap.active(False)
