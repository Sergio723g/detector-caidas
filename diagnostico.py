"""Muestra qué detecta el programa en una grabación, fase por fase."""
import sys

from benchmark import leer_csv
from deteccion import DetectorCaidas

ruta = sys.argv[1] if len(sys.argv) > 1 else "datos/caidas.csv"
detector = DetectorCaidas()
for t, x, y, z, total in leer_csv(ruta):
    resultado = detector.procesar(x, y, z, total, t)
    if resultado is not None:
        print(f"{t:7.1f} s   {resultado['texto']}")