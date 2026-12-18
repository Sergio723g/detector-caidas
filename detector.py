import time
import math

try:
    from smbus2 import SMBus
except ImportError:
    from smbus import SMBus

# ============ 1. SENSOR ============
DIRECCION = 0x4C
bus = SMBus(1)
bus.write_byte_data(DIRECCION, 0x07, 0x00)  # modo espera
bus.write_byte_data(DIRECCION, 0x08, 0x00)  # 120 lecturas por segundo
bus.write_byte_data(DIRECCION, 0x07, 0x01)  # modo activo
time.sleep(0.1)  # damos tiempo al sensor a arrancar (por eso salía 0 al principio)

def leer_eje(registro):
    while True:
        valor = bus.read_byte_data(DIRECCION, registro)
        if not (valor & 0x40):
            break
    valor = valor & 0x3F
    if valor > 31:
        valor -= 64
    return valor / 21.33

def leer_sensor():
    x = leer_eje(0x00)
    y = leer_eje(0x01)
    z = leer_eje(0x02)
    total = math.sqrt(x*x + y*y + z*z)
    return x, y, z, total

def angulo_entre(a, b):
    """Cuántos grados ha girado el sensor entre la postura a y la postura b."""
    producto = a[0]*b[0] + a[1]*b[1] + a[2]*b[2]
    largo_a = math.sqrt(a[0]**2 + a[1]**2 + a[2]**2)
    largo_b = math.sqrt(b[0]**2 + b[1]**2 + b[2]**2)
    if largo_a == 0 or largo_b == 0:
        return 0
    coseno = max(-1, min(1, producto / (largo_a * largo_b)))
    return math.degrees(math.acos(coseno))

# ============ 2. UMBRALES ============
UMBRAL_CAIDA_LIBRE = 0.5   # g
UMBRAL_GOLPE = 1.8         # g
MAX_ESPERA_GOLPE = 1.0     # segundos entre caída libre y golpe
TIEMPO_QUIETO = 2.0        # segundos que tiene que estar quieto
MAX_ESPERA_QUIETO = 6.0    # si sigue moviéndose más que esto, no es caída
MARGEN_QUIETO = 0.2        # "quieto" = total entre 0.8 y 1.2 g
ANGULO_MINIMO = 45         # grados de giro para considerar otra postura

# ============ 3. DETECTOR (máquina de estados) ============
estado = "NORMAL"
postura_antes = (0, 0, 1)
inicio_fase = 0
inicio_quieto = None

print("Detector en marcha. Pulsa Ctrl+C para salir.")
try:
    while True:
        x, y, z, total = leer_sensor()
        ahora = time.time()

        if estado == "NORMAL":
            if abs(total - 1.0) < MARGEN_QUIETO:
                postura_antes = (x, y, z)        # recordamos la postura normal
            if total < UMBRAL_CAIDA_LIBRE:
                estado = "CAIDA_LIBRE"
                inicio_fase = ahora
                print(f"[1] Caída libre ({total:.2f}g)")

        elif estado == "CAIDA_LIBRE":
            if total > UMBRAL_GOLPE:
                estado = "GOLPE"
                inicio_fase = ahora
                inicio_quieto = None
                print(f"[2] Golpe ({total:.2f}g)")
            elif ahora - inicio_fase > MAX_ESPERA_GOLPE:
                print("    No hubo golpe: falsa alarma")
                estado = "NORMAL"

        elif estado == "GOLPE":
            if abs(total - 1.0) < MARGEN_QUIETO:
                if inicio_quieto is None:
                    inicio_quieto = ahora
                elif ahora - inicio_quieto >= TIEMPO_QUIETO:
                    angulo = angulo_entre(postura_antes, (x, y, z))
                    if angulo >= ANGULO_MINIMO:
                        print(f"[3] Quieto en otra postura (giro de {angulo:.0f}°)")
                        print("🚨 ¡CAÍDA DETECTADA! 🚨")
                    else:
                        print(f"    Quieto en la misma postura ({angulo:.0f}°): no es caída")
                    estado = "NORMAL"
            else:
                inicio_quieto = None
                if ahora - inicio_fase > MAX_ESPERA_QUIETO:
                    print("    Sigue moviéndose: no es caída")
                    estado = "NORMAL"

        time.sleep(0.02)

except KeyboardInterrupt:
    print("\nDetector parado.")