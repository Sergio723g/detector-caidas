"""Proceso 2: analiza las lecturas y detecta caídas.

Va en un PROCESO aparte (no en un hilo) porque es la parte que calcula.
En Python los hilos no calculan a la vez por el GIL; un proceso tiene su
propio intérprete y puede usar otro núcleo de la Raspberry.
"""
import queue
import signal

from deteccion import DetectorCaidas


def proceso_analizador(cola_lecturas, cola_eventos, evento_parar):
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C lo gestiona el proceso principal
    detector = DetectorCaidas()
    while not evento_parar.is_set():
        try:
            ahora, x, y, z, total = cola_lecturas.get(timeout=0.5)
        except queue.Empty:
            continue
        resultado = detector.procesar(x, y, z, total, ahora)
        if resultado is not None:
            resultado["total"] = round(total, 2)
            cola_eventos.put(resultado)