#!/usr/bin/env python3
"""Teste pico/portail.py sous CPython, sans Pico : faux module `network`,
serveur sur des ports de test, requetes comme celles d'un telephone.

    python pc/test_portail.py
"""

import os
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pico"))
sys.modules.setdefault("network", type(sys)("network"))

import portail  # noqa: E402

PORT_HTTP, PORT_DNS = 18080, 18053


class SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def get(chemin):
    ouvreur = urllib.request.build_opener(SansRedirection)
    try:
        r = ouvreur.open("http://127.0.0.1:%d%s" % (PORT_HTTP, chemin), timeout=5)
        return r.status, dict(r.headers), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), ""


def requete_dns(nom):
    q = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    for morceau in nom.split("."):
        q += bytes([len(morceau)]) + morceau.encode()
    q += b"\x00\x00\x01\x00\x01"
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(5)
    s.sendto(q, ("127.0.0.1", PORT_DNS))
    r, _ = s.recvfrom(512)
    s.close()
    return r


def main():
    # Fonctions pures
    assert portail.decoder_url("mot+de%20passe%C3%A9%26%3D") == "mot de passeé&="
    assert portail.decoder_url("100%") == "100%"
    assert portail.lire_formulaire("ssid=Box%201&autre=&mdp=a%2Bb") == \
        {"ssid": "Box 1", "autre": "", "mdp": "a+b"}
    assert "&lt;b&gt;" in portail.page_formulaire("T", ["<b>"])

    with tempfile.TemporaryDirectory() as tmp:
        portail.FICHIER = os.path.join(tmp, "wifi.txt")
        assert portail.lire_identifiants() is None
        resultat = {}
        t = threading.Thread(target=lambda: resultat.setdefault("r", portail.servir(
            "Configuration du Wi-Fi", ["Livebox-1234", "Voisin <wifi>"], None, 30,
            "127.0.0.1", PORT_HTTP, PORT_DNS, journal=lambda m: None)))
        t.start()
        import time
        time.sleep(0.5)

        # DNS : toute adresse pointe vers le Pico
        r = requete_dns("connectivitycheck.gstatic.com")
        assert r[:2] == b"\x12\x34" and r[-4:] == bytes([127, 0, 0, 1]), r

        # Detection de portail (Android, Apple) : redirection vers le formulaire
        for chemin in ("/generate_204", "/hotspot-detect.html", "/connecttest.txt"):
            code, entetes, _ = get(chemin)
            assert code == 302 and entetes["Location"] == "http://127.0.0.1/", (chemin, code)

        code, _, page = get("/")
        assert code == 200 and "Livebox-1234" in page and "Voisin &lt;wifi&gt;" in page

        corps = urllib.parse.urlencode({"ssid": "Livebox-1234", "autre": "",
                                        "mdp": "mot de passe=é&+"}).encode()
        r = urllib.request.urlopen("http://127.0.0.1:%d/enregistrer" % PORT_HTTP,
                                   corps, timeout=5)
        assert r.status == 200 and "enregistré" in r.read().decode()
        t.join(10)
        assert resultat["r"] == ("Livebox-1234", "mot de passe=é&+"), resultat
        assert portail.lire_identifiants() == ("Livebox-1234", "mot de passe=é&+")

        # Delai ecoule sans reponse -> None
        assert portail.servir("T", [], None, 1, "127.0.0.1", PORT_HTTP, PORT_DNS,
                              journal=lambda m: None) is None
        portail.oublier()
        assert portail.lire_identifiants() is None
    print("portail.py : tous les tests passent")


if __name__ == "__main__":
    main()
