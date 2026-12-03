# Calculs de dates sans `datetime` (compatible MicroPython).
# Repris de astro-weather-hub/pico/spaceweather.py.


def days_from_civil(y, m, d):
    """Jours depuis le 1970-01-01 (algorithme de H. Hinnant)."""
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(z):
    """Inverse de days_from_civil : jour -> (annee, mois, jour)."""
    z += 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    return y + (m <= 2), m, d


def _last_sunday(y, m):
    """Jour (1-31) du dernier dimanche du mois m (mars ou octobre)."""
    z = days_from_civil(y, m, 31)
    return 31 - (z + 4) % 7          # (z+4)%7 : 0 = dimanche


def utc_offset_hours(y, m, d, h, base, eu_dst=True):
    """Decalage local (heures) avec l'heure d'ete europeenne si demandee.
    (y, m, d, h) : date et heure UTC."""
    if not eu_dst:
        return base
    start = (3, _last_sunday(y, 3))
    end = (10, _last_sunday(y, 10))
    now = (m, d)
    summer = (start < now < end) or (now == start and h >= 1) or (now == end and h < 1)
    return base + (1 if summer else 0)


def local_now(utc, base, eu_dst=True):
    """utc = (annee, mois, jour, heure, minute) -> meme tuple en heure locale."""
    y, m, d, h, mi = utc
    h += utc_offset_hours(y, m, d, h, base, eu_dst)
    z = days_from_civil(y, m, d) + h // 24
    y, m, d = civil_from_days(z)
    return y, m, d, h % 24, mi


def jour_semaine(y, m, d):
    """0 = lundi ... 6 = dimanche (le 1970-01-01 etait un jeudi)."""
    return (days_from_civil(y, m, d) + 3) % 7
