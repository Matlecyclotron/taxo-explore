# Wi-Fi et heure NTP pour le Pico W.
# Repris de astro-weather-hub/pico/net.py (sans open_url : ce projet
# n'appelle aucune API depuis le Pico).

import time
import network


def connect(ssid, password, timeout_s=30):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(ssid, password)
        t0 = time.time()
        while not wlan.isconnected():
            if time.time() - t0 > timeout_s:
                raise OSError("Wi-Fi: echec de connexion a %s" % ssid)
            time.sleep(0.5)
    return wlan


def disconnect():
    wlan = network.WLAN(network.STA_IF)
    try:
        wlan.disconnect()
    except Exception:
        pass
    wlan.active(False)


def sync_time():
    """Regle l'horloge interne sur l'heure UTC (NTP)."""
    import ntptime
    for _ in range(3):
        try:
            ntptime.settime()
            return
        except Exception:
            time.sleep(2)
    raise OSError("NTP injoignable")


def utc_now():
    t = time.gmtime()
    return t[0], t[1], t[2], t[3], t[4]
