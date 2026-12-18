import time
try:
    from smbus2 import SMBus
except ImportError:
    from smbus import SMBus

DIRECCION = 0x4C   # el número que salió en la tabla (4c)
bus = SMBus(1)     # el canal I2C número 1 de la Raspberry

# Configurar el sensor
bus.write_byte_data(DIRECCION, 0x07, 0x00)  # modo espera (para poder configurarlo)
bus.write_byte_data(DIRECCION, 0x08, 0x00)  # que mida 120 veces por segundo
bus.write_byte_data(DIRECCION, 0x07, 0x01)  # modo activo: empieza a medir

def leer_eje(registro):
    while True:
        valor = bus.read_byte_data(DIRECCION, registro)
        if not (valor & 0x40):   # si el sensor estaba actualizando el dato, leemos otra vez
            break
    valor = valor & 0x3F         # nos quedamos solo con el dato (6 bits)
    if valor > 31:               # convertir a número negativo cuando toca
        valor -= 64
    return valor / 21.33         # pasar a unidades "g"

while True:
    x = leer_eje(0x00)
    y = leer_eje(0x01)
    z = leer_eje(0x02)
    total = (x**2 + y**2 + z**2) ** 0.5
    print(f"X={x:+.2f}g  Y={y:+.2f}g  Z={z:+.2f}g  | total={total:.2f}g")
    time.sleep(0.02)