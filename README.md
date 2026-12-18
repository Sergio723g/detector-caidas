# Detector de caídas en tiempo real con Raspberry Pi 5

Proyecto final de **Arquitectura de Computadores** (Universidad de Deusto, 2026-2027).
Grupo: Ander Iglesias Ruiz, Igor Corral Rosero, Aitor Perez Marquez y Sergio Goncalves.

Una Raspberry Pi 5 con un acelerómetro detecta caídas buscando 3 fases seguidas:
**caída libre** (< 0.5 g) → **golpe** (> 1.8 g) → **quietud en otra postura** (giro ≥ 45°).
Si hay caída, suena una alarma con cuenta atrás de 10 s; el botón la cancela.
Manteniendo el botón 2 s se pide ayuda (SOS).

## Hardware
| Pieza | Conexión |
|---|---|
| Acelerómetro Grove MMA7660 (I2C, 0x4C) | 3.3V pin 1, SDA pin 3, SCL pin 5, GND pin 6 |
| Buzzer Grove | 5V pin 4, GND pin 14, señal GPIO17 (pin 11) |
| Botón con LED Grove | 3.3V pin 17, GND pin 20, botón GPIO27 (pin 13), LED GPIO22 (pin 15) |

## Arquitectura (3 procesos)
- **Principal** (`main.py`): hilos *sensor* (I2C ~100 Hz), *eventos*, *alarma* y el hilo del botón (gpiozero).
- **Analizador** (`analizador.py`): máquina de estados de `deteccion.py`, en otro núcleo.
- **Web** (`web.py`): Flask + SQLite, con gráfica en tiempo real en `http://grupo11.local:5000`.

Comunicación: `multiprocessing.Queue` entre procesos; dentro del principal, `queue.Queue`,
`threading.Event` y un `threading.Lock` que protege el estado del sistema.

## Cómo ejecutarlo
```bash
sudo apt install -y python3-flask python3-matplotlib
python3 main.py              # detector + web
python3 benchmark.py 400     # pruebas de rendimiento ("modo residencia")
python3 grabar_datos.py X    # grabar datos del sensor en datos/X.csv
```

## Resultados
**Rendimiento** (400 residentes simulados, 10,3 millones de lecturas):

| Versión | Tiempo | Aceleración |
|---|---|---|
| Normal (1 núcleo) | 2,53 s | 1,00x |
| Hilos (4) | 2,67 s | 0,95x |
| Procesos (2) | 1,30 s | 1,94x |
| Procesos (4) | 0,87 s | 2,91x |

Los hilos no aceleran el cálculo por el GIL de Python; los procesos sí, porque cada uno usa su propio núcleo.

**Fiabilidad:** 20 de 20 caídas detectadas y 0 falsas alarmas en 2 minutos de movimientos normales.