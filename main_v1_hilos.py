"""Detector de caídas - Proceso 1: hardware.

Hilos:
  - hilo_sensor:   lee el acelerómetro (I2C) y mete las lecturas en cola_lecturas
  - hilo_detector: saca lecturas de cola_lecturas y decide si hay caída
  - hilo_alarma:   buzzer + luz + cuenta atrás; espera a evento_cancelar
  - botón:         gpiozero ejecuta sus funciones en su propio hilo interno
"""
import queue
import threading
import time
from signal import pause

from gpiozero import Buzzer, Button, LED

from sensor import Acelerometro
from deteccion import DetectorCaidas

# ---------- Configuración ----------
PIN_BUZZER = 17         # GPIO17 = pin físico 11
PIN_BOTON = 27          # GPIO27 = pin físico 13 (cable blanco)
PIN_LUZ = 22            # GPIO22 = pin físico 15 (cable amarillo)
PERIODO_MUESTREO = 0.02 # 50 lecturas por segundo
CUENTA_ATRAS = 10       # segundos para cancelar una falsa alarma
TIEMPO_SOS = 2          # segundos manteniendo el botón = SOS

# ---------- Comunicación entre hilos ----------
cola_lecturas = queue.Queue(maxsize=200)  # sensor -> detector
cola_alarmas = queue.Queue()              # detector / botón -> alarma
evento_cancelar = threading.Event()       # botón -> alarma
evento_parar = threading.Event()          # main -> todos (apagado limpio)

lock_estado = threading.Lock()            # protege estado_sistema
estado_sistema = "VIGILANDO"              # "VIGILANDO" o "ALARMA"

# ---------- Hardware ----------
sensor = Acelerometro()
buzzer = Buzzer(PIN_BUZZER)
luz = LED(PIN_LUZ)
boton = Button(PIN_BOTON, hold_time=TIEMPO_SOS)


# ---------- Estado compartido (siempre con el lock) ----------
def leer_estado():
    with lock_estado:
        return estado_sistema


def activar_alarma_si_libre():
    """Pasa a ALARMA solo si estábamos VIGILANDO. Comprobar y cambiar se hace
    dentro del MISMO lock: así el detector y el botón no pueden activar dos
    alarmas a la vez (evitamos una condición de carrera)."""
    global estado_sistema
    with lock_estado:
        if estado_sistema == "VIGILANDO":
            estado_sistema = "ALARMA"
            return True
        return False


def volver_a_vigilar():
    global estado_sistema
    with lock_estado:
        estado_sistema = "VIGILANDO"


def esperar_evento(evento, segundos):
    """Espera a 'evento' como mucho 'segundos' (None = sin límite).
    Devuelve True si el evento llegó. También sale si cerramos el programa."""
    limite = None if segundos is None else time.time() + segundos
    while not evento_parar.is_set():
        espera = 0.5
        if limite is not None:
            restante = limite - time.time()
            if restante <= 0:
                return False
            espera = min(espera, restante)
        if evento.wait(timeout=espera):
            return True
    return False


# ---------- Hilos ----------
def hilo_sensor():
    while not evento_parar.is_set():
        try:
            x, y, z, total = sensor.leer()
            cola_lecturas.put_nowait((time.time(), x, y, z, total))
        except queue.Full:
            pass  # si el detector va atrasado, tiramos la lectura en vez de bloquear
        except OSError as error:
            print(f"Error leyendo el sensor: {error}")
        # Ritmo de muestreo: espera 20 ms, pero despierta al instante si hay que parar
        evento_parar.wait(PERIODO_MUESTREO)


def hilo_detector():
    detector = DetectorCaidas()
    while not evento_parar.is_set():
        try:
            ahora, x, y, z, total = cola_lecturas.get(timeout=0.5)
        except queue.Empty:
            continue
        resultado = detector.procesar(x, y, z, total, ahora)
        if resultado is None:
            continue
        print(resultado["texto"])
        if resultado["tipo"] == "CAIDA" and activar_alarma_si_libre():
            cola_alarmas.put("CAÍDA")


def hilo_alarma():
    while not evento_parar.is_set():
        try:
            motivo = cola_alarmas.get(timeout=0.5)
        except queue.Empty:
            continue

        evento_cancelar.clear()
        luz.blink(on_time=0.2, off_time=0.2)
        buzzer.beep(on_time=0.1, off_time=0.4)

        cancelada = False
        if motivo == "CAÍDA":
            print(f"🚨 ¡CAÍDA DETECTADA! Pulsa el botón antes de {CUENTA_ATRAS} s si es falsa alarma.")
            cancelada = esperar_evento(evento_cancelar, CUENTA_ATRAS)

        if cancelada:
            print("✅ Alarma cancelada (falsa alarma).")
        else:
            print(f"🆘 AYUDA NECESARIA ({motivo}). Pulsa el botón cuando llegue la ayuda.")
            evento_cancelar.clear()
            buzzer.beep(on_time=0.5, off_time=0.5)
            luz.on()
            if esperar_evento(evento_cancelar, None):
                print("✅ Alarma atendida.")

        buzzer.off()
        luz.off()
        volver_a_vigilar()


# ---------- Botón (gpiozero lo ejecuta en su propio hilo) ----------
def al_pulsar_boton():
    if leer_estado() == "ALARMA":
        evento_cancelar.set()


def al_mantener_boton():
    if activar_alarma_si_libre():
        print("🆘 SOS: botón mantenido pulsado")
        cola_alarmas.put("SOS")


# ---------- Programa principal ----------
def main():
    boton.when_pressed = al_pulsar_boton
    boton.when_held = al_mantener_boton

    hilos = [
        threading.Thread(target=hilo_sensor, name="sensor"),
        threading.Thread(target=hilo_detector, name="detector"),
        threading.Thread(target=hilo_alarma, name="alarma"),
    ]
    for hilo in hilos:
        hilo.start()

    print("Detector de caídas en marcha. Ctrl+C para salir.")
    try:
        pause()  # el hilo principal espera sin gastar CPU
    except KeyboardInterrupt:
        print("\nParando...")
    finally:
        evento_parar.set()       # avisamos a todos los hilos
        for hilo in hilos:
            hilo.join()          # esperamos a que terminen
        buzzer.off()
        luz.off()
        sensor.cerrar()
        print("Detector parado.")


if __name__ == "__main__":
    main()