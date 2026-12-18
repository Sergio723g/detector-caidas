"""Graba las lecturas del acelerómetro en un archivo CSV.
Uso: python3 grabar_datos.py NOMBRE   (Ctrl+C para parar)"""
import csv
import os
import sys
import time

from sensor import Acelerometro

nombre = sys.argv[1] if len(sys.argv) > 1 else "grabacion"
os.makedirs("datos", exist_ok=True)
ruta = f"datos/{nombre}.csv"

sensor = Acelerometro()
print(f"Grabando en {ruta}. Pulsa Ctrl+C para parar.")
muestras = 0
with open(ruta, "w", newline="") as archivo:
    escritor = csv.writer(archivo)
    escritor.writerow(["t", "x", "y", "z", "total"])
    inicio = time.time()
    try:
        while True:
            x, y, z, total = sensor.leer()
            escritor.writerow([f"{time.time() - inicio:.3f}",
                               f"{x:.3f}", f"{y:.3f}", f"{z:.3f}", f"{total:.3f}"])
            muestras += 1
            time.sleep(0.01)   # unas 100 lecturas por segundo
    except KeyboardInterrupt:
        pass
sensor.cerrar()
print(f"\nGuardadas {muestras} lecturas en {ruta}")