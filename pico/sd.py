# Montage de la carte microSD de l'Inky Frame sur /sd.
# Broches d'apres les exemples Pimoroni pour l'Inky Frame (SPI0).

import machine
import os

import sdcard

POINT = "/sd"


def monter(point=POINT):
    try:
        os.stat(point + "/especes")
        return                      # deja montee
    except OSError:
        pass
    spi = machine.SPI(0, sck=machine.Pin(18, machine.Pin.OUT),
                      mosi=machine.Pin(19, machine.Pin.OUT),
                      miso=machine.Pin(16, machine.Pin.OUT))
    carte = sdcard.SDCard(spi, machine.Pin(22))
    os.mount(carte, point)
