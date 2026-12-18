"""Máquina de estados que detecta caídas a partir de las lecturas."""
import math

# Umbrales elegidos a partir de nuestras pruebas reales
UMBRAL_CAIDA_LIBRE = 0.5   # g
UMBRAL_GOLPE = 1.8         # g (los golpes con la mano llegaban a ~1.8)
MAX_ESPERA_GOLPE = 1.0     # s entre caída libre y golpe
TIEMPO_QUIETO = 2.0        # s quieto para confirmar
MAX_ESPERA_QUIETO = 6.0    # s; si sigue moviéndose, no es caída
MARGEN_QUIETO = 0.3        # "quieto" = total entre 0.8 y 1.2 g
ANGULO_MINIMO = 45         # grados de giro para "otra postura"


def angulo_entre(a, b):
    """Grados que ha girado el sensor entre la postura a y la postura b."""
    producto = a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
    largo_a = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
    largo_b = math.sqrt(b[0] ** 2 + b[1] ** 2 + b[2] ** 2)
    if largo_a == 0 or largo_b == 0:
        return 0
    coseno = max(-1, min(1, producto / (largo_a * largo_b)))
    return math.degrees(math.acos(coseno))


class DetectorCaidas:
    """Recibe lecturas una a una. Devuelve un diccionario cuando pasa algo
    (cambio de fase, caída o falsa alarma) o None si no pasa nada."""

    def __init__(self):
        self.fase = "NORMAL"
        self.postura_antes = (0, 0, 1)
        self.inicio_fase = 0
        self.inicio_quieto = None

    def procesar(self, x, y, z, total, ahora):
        if self.fase == "NORMAL":
            if abs(total - 1.0) < MARGEN_QUIETO:
                self.postura_antes = (x, y, z)   # recordamos la postura normal
            if total < UMBRAL_CAIDA_LIBRE:
                self.fase = "CAIDA_LIBRE"
                self.inicio_fase = ahora
                return {"tipo": "FASE", "texto": f"[1] Caída libre ({total:.2f}g)"}

        elif self.fase == "CAIDA_LIBRE":
            if total > UMBRAL_GOLPE:
                self.fase = "GOLPE"
                self.inicio_fase = ahora
                self.inicio_quieto = None
                return {"tipo": "FASE", "texto": f"[2] Golpe ({total:.2f}g)"}
            if ahora - self.inicio_fase > MAX_ESPERA_GOLPE:
                self.fase = "NORMAL"
                return {"tipo": "DESCARTADA", "texto": "    No hubo golpe: falsa alarma"}

        elif self.fase == "GOLPE":
            if abs(total - 1.0) < MARGEN_QUIETO:
                if self.inicio_quieto is None:
                    self.inicio_quieto = ahora
                elif ahora - self.inicio_quieto >= TIEMPO_QUIETO:
                    self.fase = "NORMAL"
                    angulo = angulo_entre(self.postura_antes, (x, y, z))
                    if angulo >= ANGULO_MINIMO:
                        return {"tipo": "CAIDA",
                                "texto": f"[3] Quieto en otra postura (giro de {angulo:.0f}°)"}
                    return {"tipo": "DESCARTADA",
                            "texto": f"    Quieto en la misma postura ({angulo:.0f}°): no es caída"}
            else:
                self.inicio_quieto = None
                if ahora - self.inicio_fase > MAX_ESPERA_QUIETO:
                    self.fase = "NORMAL"
                    return {"tipo": "DESCARTADA", "texto": "    Sigue moviéndose: no es caída"}

        return None