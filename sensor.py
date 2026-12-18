"""Lectura del acelerómetro Grove MMA7660 por el bus I2C."""
import math
import time

try:
    from smbus2 import SMBus
except ImportError:
    from smbus import SMBus


class Acelerometro:
    DIRECCION = 0x4C  # dirección I2C del sensor (salió en i2cdetect)

    def __init__(self, numero_bus=1):
        self.bus = SMBus(numero_bus)
        self.bus.write_byte_data(self.DIRECCION, 0x07, 0x00)  # modo espera
        self.bus.write_byte_data(self.DIRECCION, 0x08, 0x00)  # 120 lecturas/s
        self.bus.write_byte_data(self.DIRECCION, 0x07, 0x01)  # modo activo
        time.sleep(0.1)  # el sensor necesita un momento para arrancar

    def _leer_eje(self, registro):
        while True:
            valor = self.bus.read_byte_data(self.DIRECCION, registro)
            if not (valor & 0x40):      # el dato no se estaba actualizando
                break
        valor = valor & 0x3F            # 6 bits de dato
        if valor > 31:                  # número negativo
            valor -= 64
        return valor / 21.33            # pasar a "g"

    def leer(self):
        """Devuelve (x, y, z, total) en g."""
        x = self._leer_eje(0x00)
        y = self._leer_eje(0x01)
        z = self._leer_eje(0x02)
        total = math.sqrt(x * x + y * y + z * z)
        return x, y, z, total

    def cerrar(self):
        self.bus.close()