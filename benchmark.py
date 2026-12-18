"""Pruebas de rendimiento ("modo residencia") y de fiabilidad.

Modo residencia: simulamos N residentes, cada uno con su sensor, usando los
datos grabados con el sensor real. Analizamos todos de 3 formas:
  1. Normal (secuencial): uno detrás de otro, 1 núcleo.
  2. Hilos: 4 hilos. Por el GIL de Python, solo 1 hilo calcula a la vez.
  3. Procesos: 1, 2 y 4 procesos, cada uno con su intérprete y su núcleo.

Uso: python3 benchmark.py [NUMERO_DE_RESIDENTES]   (por defecto 40)
"""
import csv
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

from deteccion import DetectorCaidas

N_RESIDENTES = int(sys.argv[1]) if len(sys.argv) > 1 else 40
DATOS = None  # grabación completa (caídas + movimientos normales)


def leer_csv(ruta, desfase=0.0):
    with open(ruta) as archivo:
        filas = list(csv.DictReader(archivo))
    return [(float(f["t"]) + desfase, float(f["x"]), float(f["y"]),
             float(f["z"]), float(f["total"])) for f in filas]


def cargar_datos():
    global DATOS
    caidas = leer_csv("datos/caidas.csv")
    # los datos "normales" van detrás, con el tiempo desplazado para que siga avanzando
    normal = leer_csv("datos/normal.csv", desfase=caidas[-1][0] + 5)
    DATOS = caidas + normal


def contar_caidas(lecturas):
    detector = DetectorCaidas()
    caidas = 0
    for t, x, y, z, total in lecturas:
        resultado = detector.procesar(x, y, z, total, t)
        if resultado is not None and resultado["tipo"] == "CAIDA":
            caidas += 1
    return caidas


def analizar_residente(numero):
    """Analiza el sensor de un residente (todos reproducen la grabación real)."""
    if DATOS is None:   # cada proceso nuevo carga su propia copia de los datos
        cargar_datos()
    return contar_caidas(DATOS)


# ---------- Las 3 versiones ----------
def version_normal():
    return [analizar_residente(i) for i in range(N_RESIDENTES)]


def version_hilos(n_hilos):
    with ThreadPoolExecutor(max_workers=n_hilos) as hilos:
        return list(hilos.map(analizar_residente, range(N_RESIDENTES)))


def version_procesos(n_procesos):
    with ProcessPoolExecutor(max_workers=n_procesos) as procesos:
        return list(procesos.map(analizar_residente, range(N_RESIDENTES)))


def medir(nombre, funcion, *argumentos):
    print(f"  Ejecutando: {nombre}...", flush=True)
    inicio = time.perf_counter()
    resultados = funcion(*argumentos)
    segundos = time.perf_counter() - inicio
    return {"version": nombre, "segundos": segundos, "caidas": sum(resultados)}


def main():
    cargar_datos()
    muestras_totales = N_RESIDENTES * len(DATOS)
    print(f"Modo residencia: {N_RESIDENTES} residentes x {len(DATOS)} lecturas "
          f"= {muestras_totales} lecturas a analizar\n")

    pruebas = [
        medir("Normal (1 núcleo)", version_normal),
        medir("Hilos (4)", version_hilos, 4),
        medir("Procesos (1)", version_procesos, 1),
        medir("Procesos (2)", version_procesos, 2),
        medir("Procesos (4)", version_procesos, 4),
    ]

    base = pruebas[0]["segundos"]
    print(f"\n{'Versión':<20}{'Tiempo (s)':>12}{'Lecturas/s':>14}{'Aceleración':>14}")
    for p in pruebas:
        p["lecturas_s"] = muestras_totales / p["segundos"]
        p["aceleracion"] = base / p["segundos"]
        print(f"{p['version']:<20}{p['segundos']:>12.2f}{p['lecturas_s']:>14,.0f}"
              f"{p['aceleracion']:>13.2f}x")

    # Comprobación: todas las versiones deben dar EL MISMO resultado
    iguales = len({p["caidas"] for p in pruebas}) == 1
    print("\nTodas las versiones detectan lo mismo:", "✅ sí" if iguales else "❌ NO")

    # ---------- Fiabilidad ----------
    print("\nFIABILIDAD (con los datos reales grabados):")
    aciertos = contar_caidas(leer_csv("datos/caidas.csv"))
    falsas = contar_caidas(leer_csv("datos/normal.csv"))
    print(f"  Caídas detectadas en 'caidas.csv': {aciertos}")
    print(f"  Falsas alarmas en 'normal.csv':    {falsas}")

    # ---------- Guardar resultados ----------
    os.makedirs("resultados", exist_ok=True)
    with open("resultados/rendimiento.csv", "w", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(["version", "segundos", "lecturas_por_segundo", "aceleracion"])
        for p in pruebas:
            escritor.writerow([p["version"], f"{p['segundos']:.3f}",
                               f"{p['lecturas_s']:.0f}", f"{p['aceleracion']:.2f}"])

    try:
        import matplotlib
        matplotlib.use("Agg")   # dibujar en un archivo, sin pantalla
        import matplotlib.pyplot as plt
        nombres = [p["version"] for p in pruebas]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))
        ax1.bar(nombres, [p["segundos"] for p in pruebas], color="#1565c0")
        ax1.set_title(f"Tiempo total ({N_RESIDENTES} residentes)")
        ax1.set_ylabel("segundos (menos es mejor)")
        ax2.bar(nombres, [p["aceleracion"] for p in pruebas], color="#2e7d32")
        ax2.axhline(1, color="gray", linestyle="--")
        ax2.set_title("Aceleración respecto a la versión normal")
        ax2.set_ylabel("veces más rápido")
        for ax in (ax1, ax2):
            ax.tick_params(axis="x", rotation=25)
        fig.tight_layout()
        fig.savefig("resultados/rendimiento.png", dpi=120)
        print("\nGráfica guardada en resultados/rendimiento.png")
    except ImportError:
        print("\n(No está matplotlib: no se ha hecho la gráfica)")


if __name__ == "__main__":
    main()