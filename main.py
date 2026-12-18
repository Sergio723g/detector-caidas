"""Detector de caídas - versión final. Proceso principal (hardware).

PROCESOS
  1. Principal (este archivo): sensor, alarma y botón.
  2. Analizador (analizador.py): máquina de estados, en otro núcleo.
  3. Web (web.py): Flask + SQLite.

HILOS de este proceso
  - sensor:  lee el I2C ~100 veces/s  -> cola_lecturas
  - eventos: recibe resultados del analizador <- cola_eventos
  - alarma:  buzzer + luz + cuenta atrás (espera a evento_cancelar)
  - botón:   gpiozero ejecuta sus funciones en su propio hilo

COMUNICACIÓN
  Entre procesos:   cola_lecturas, cola_eventos, cola_web (multiprocessing.Queue)
                    evento_parar (multiprocessing.Event)
  Dentro de este:   cola_alarmas (queue.Queue), evento_cancelar (threading.Event),
                    lock_estado (threading.Lock) protege 'estado'
"""
import multiprocessing as mp
import queue
import threading
import time
from signal import pause

from gpiozero import Buzzer, Button, LED

from analizador import proceso_analizador
from sensor import Acelerometro
from web import proceso_web

PIN_BUZZER = 17         # GPIO17 = pin físico 11
PIN_BOTON = 27          # GPIO27 = pin físico 13 (cable blanco)
PIN_LUZ = 22            # GPIO22 = pin físico 15 (cable amarillo)
PERIODO_MUESTREO = 0.01 # ~100 lecturas por segundo
CADA_N_A_LA_WEB = 5     # a la web 1 de cada 5 lecturas (20/s bastan para la gráfica)
CUENTA_ATRAS = 10       # segundos para cancelar una falsa alarma
TIEMPO_SOS = 2          # segundos manteniendo el botón = SOS


class SistemaHardware:
    def __init__(self, cola_lecturas, cola_eventos, cola_web, evento_parar):
        self.cola_lecturas = cola_lecturas
        self.cola_eventos = cola_eventos
        self.cola_web = cola_web
        self.evento_parar = evento_parar

        self.sensor = Acelerometro()
        self.buzzer = Buzzer(PIN_BUZZER)
        self.luz = LED(PIN_LUZ)
        self.boton = Button(PIN_BOTON, hold_time=TIEMPO_SOS)
        self.boton.when_pressed = self.al_pulsar_boton
        self.boton.when_held = self.al_mantener_boton

        self.cola_alarmas = queue.Queue()
        self.evento_cancelar = threading.Event()
        self.lock_estado = threading.Lock()
        self.estado = "VIGILANDO"
        self.hilos = []

    # ---------- Comunicación ----------
    def avisar_web(self, *mensaje):
        try:
            self.cola_web.put_nowait(mensaje)
        except queue.Full:
            pass  # si la web va lenta, el hardware NO se bloquea

    # ---------- Estado compartido (siempre con el lock) ----------
    def leer_estado(self):
        with self.lock_estado:
            return self.estado

    def activar_alarma_si_libre(self):
        """Comprobar y cambiar dentro del MISMO lock: así el analizador y el
        botón no pueden activar dos alarmas a la vez (condición de carrera)."""
        with self.lock_estado:
            if self.estado == "VIGILANDO":
                self.estado = "ALARMA"
                return True
            return False

    def volver_a_vigilar(self, mensaje):
        with self.lock_estado:
            self.estado = "VIGILANDO"
        print(mensaje)
        self.avisar_web("estado", "VIGILANDO", mensaje)

    def esperar_evento(self, evento, segundos):
        """Espera a 'evento' como mucho 'segundos' (None = sin límite).
        Devuelve True si llegó. También sale si se está cerrando el programa."""
        limite = None if segundos is None else time.time() + segundos
        while not self.evento_parar.is_set():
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
    def hilo_sensor(self):
        contador = 0
        while not self.evento_parar.is_set():
            try:
                x, y, z, total = self.sensor.leer()
                ahora = time.time()
                self.cola_lecturas.put_nowait((ahora, x, y, z, total))
                contador += 1
                if contador % CADA_N_A_LA_WEB == 0:
                    self.avisar_web("lectura", ahora, total)
            except queue.Full:
                pass  # si el analizador va atrasado, tiramos la lectura
            except OSError as error:
                print(f"Error leyendo el sensor: {error}")
            # Ritmo de muestreo: espera 10 ms, pero despierta al instante si hay que parar
            self.evento_parar.wait(PERIODO_MUESTREO)

    def hilo_eventos(self):
        while not self.evento_parar.is_set():
            try:
                resultado = self.cola_eventos.get(timeout=0.5)
            except queue.Empty:
                continue
            print(resultado["texto"])
            self.avisar_web("evento", resultado)
            if resultado["tipo"] == "CAIDA" and self.activar_alarma_si_libre():
                self.cola_alarmas.put("CAÍDA")

    def hilo_alarma(self):
        while not self.evento_parar.is_set():
            try:
                motivo = self.cola_alarmas.get(timeout=0.5)
            except queue.Empty:
                continue

            self.evento_cancelar.clear()
            self.luz.blink(on_time=0.2, off_time=0.2)
            self.buzzer.beep(on_time=0.1, off_time=0.4)

            if motivo == "CAÍDA":
                mensaje = f"🚨 ¡CAÍDA DETECTADA! Pulsa el botón antes de {CUENTA_ATRAS} s si es falsa alarma."
                print(mensaje)
                self.avisar_web("estado", "ALARMA", mensaje)
                cancelada = self.esperar_evento(self.evento_cancelar, CUENTA_ATRAS)
                if self.evento_parar.is_set():
                    break
                if cancelada:
                    self.buzzer.off()
                    self.luz.off()
                    self.volver_a_vigilar("✅ Alarma cancelada (falsa alarma).")
                    continue

            mensaje = f"🆘 AYUDA NECESARIA ({motivo}). Pulsa el botón cuando llegue la ayuda."
            print(mensaje)
            self.avisar_web("estado", "ALARMA", mensaje)
            self.evento_cancelar.clear()
            self.buzzer.beep(on_time=0.5, off_time=0.5)
            self.luz.on()
            atendida = self.esperar_evento(self.evento_cancelar, None)
            self.buzzer.off()
            self.luz.off()
            if atendida:
                self.volver_a_vigilar("✅ Alarma atendida.")

    # ---------- Botón (gpiozero lo ejecuta en su propio hilo) ----------
    def al_pulsar_boton(self):
        if self.leer_estado() == "ALARMA":
            self.evento_cancelar.set()

    def al_mantener_boton(self):
        if self.activar_alarma_si_libre():
            print("🆘 SOS: botón mantenido pulsado")
            self.cola_alarmas.put("SOS")

    # ---------- Arranque y parada ----------
    def arrancar(self):
        self.hilos = [
            threading.Thread(target=self.hilo_sensor, name="sensor"),
            threading.Thread(target=self.hilo_eventos, name="eventos"),
            threading.Thread(target=self.hilo_alarma, name="alarma"),
        ]
        for hilo in self.hilos:
            hilo.start()

    def apagar(self):
        for hilo in self.hilos:
            hilo.join()
        self.buzzer.off()
        self.luz.off()
        self.sensor.cerrar()


def main():
    # "spawn": cada proceso nuevo arranca limpio, sin heredar los pines GPIO del principal
    ctx = mp.get_context("spawn")
    cola_lecturas = ctx.Queue(maxsize=1000)
    cola_eventos = ctx.Queue()
    cola_web = ctx.Queue(maxsize=1000)
    evento_parar = ctx.Event()

    analizador = ctx.Process(target=proceso_analizador, name="analizador",
                             args=(cola_lecturas, cola_eventos, evento_parar))
    web = ctx.Process(target=proceso_web, name="web",
                      args=(cola_web, evento_parar), daemon=True)
    analizador.start()
    web.start()

    sistema = SistemaHardware(cola_lecturas, cola_eventos, cola_web, evento_parar)
    sistema.arrancar()
    print("Detector en marcha. Web: http://grupo11.local:5000   (Ctrl+C para salir)")
    try:
        pause()  # el hilo principal espera sin gastar CPU
    except KeyboardInterrupt:
        print("\nParando...")
    finally:
        evento_parar.set()                # avisamos a todos los hilos y procesos
        sistema.apagar()                  # esperamos a los hilos (join)
        cola_lecturas.cancel_join_thread()  # no esperar a vaciar colas al salir
        cola_web.cancel_join_thread()
        analizador.join(timeout=3)
        web.terminate()                   # Flask no tiene una forma sencilla de pararse solo
        web.join()
        print("Detector parado.")


if __name__ == "__main__":
    main()