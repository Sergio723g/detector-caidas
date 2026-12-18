"""Proceso 3: servidor web (Flask) + base de datos (SQLite).

Hilos de este proceso:
  - hilo_receptor: recibe mensajes del proceso principal por cola_web,
    actualiza 'estado' (protegido con lock) y guarda eventos en SQLite.
  - hilos de Flask: atienden a cada navegador que pide /api/estado.
"""
import collections
import logging
import queue
import signal
import sqlite3
import threading
import time
from contextlib import closing

from flask import Flask, jsonify

RUTA_BD = "eventos.db"

app = Flask(__name__)
lock = threading.Lock()   # protege 'estado' (lo usan el receptor y Flask)
estado = {
    "sistema": "VIGILANDO",
    "mensaje": "Sistema en marcha",
    "lecturas": collections.deque(maxlen=200),  # últimos ~10 s de la gráfica
}


# ---------- Base de datos ----------
def crear_bd():
    with closing(sqlite3.connect(RUTA_BD)) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS eventos (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       fecha TEXT, tipo TEXT, texto TEXT, total REAL)""")


def guardar_evento(tipo, texto, total=None):
    with closing(sqlite3.connect(RUTA_BD)) as con, con:
        con.execute("INSERT INTO eventos (fecha, tipo, texto, total) VALUES (?, ?, ?, ?)",
                    (time.strftime("%Y-%m-%d %H:%M:%S"), tipo, texto, total))


def leer_eventos(cuantos=15):
    with closing(sqlite3.connect(RUTA_BD)) as con:
        filas = con.execute("SELECT fecha, tipo, texto, total FROM eventos "
                            "ORDER BY id DESC LIMIT ?", (cuantos,)).fetchall()
    return [{"fecha": f, "tipo": t, "texto": x, "total": g} for f, t, x, g in filas]


# ---------- Hilo receptor ----------
def hilo_receptor(cola_web, evento_parar):
    while not evento_parar.is_set():
        try:
            tipo, *datos = cola_web.get(timeout=0.5)
        except queue.Empty:
            continue
        if tipo == "lectura":
            _, total = datos
            with lock:
                estado["lecturas"].append(round(total, 2))
        elif tipo == "estado":
            sistema, mensaje = datos
            with lock:
                estado["sistema"] = sistema
                estado["mensaje"] = mensaje
            guardar_evento("ESTADO", mensaje)
        elif tipo == "evento":
            evento = datos[0]
            guardar_evento(evento["tipo"], evento["texto"].strip(), evento.get("total"))


# ---------- Páginas ----------
@app.route("/")
def pagina():
    return PAGINA_HTML


@app.route("/api/estado")
def api_estado():
    with lock:   # copiamos rápido y soltamos el lock antes de leer la BD
        copia = {"sistema": estado["sistema"],
                 "mensaje": estado["mensaje"],
                 "lecturas": list(estado["lecturas"])}
    copia["eventos"] = leer_eventos()
    return jsonify(copia)


def proceso_web(cola_web, evento_parar):
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C lo gestiona el proceso principal
    crear_bd()
    threading.Thread(target=hilo_receptor, args=(cola_web, evento_parar),
                     name="receptor", daemon=True).start()
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # que Flask no llene la terminal
    app.run(host="0.0.0.0", port=5000, threaded=True)


PAGINA_HTML = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Detector de caídas</title>
<style>
 body{font-family:sans-serif;max-width:900px;margin:20px auto;padding:0 10px}
 #estado{font-size:28px;padding:15px;border-radius:8px;color:#fff;text-align:center}
 .VIGILANDO{background:#2e7d32}.ALARMA{background:#c62828}
 canvas{width:100%;border:1px solid #ccc}
 table{width:100%;border-collapse:collapse}td,th{border-bottom:1px solid #ddd;padding:4px;text-align:left}
</style></head><body>
<h1>Detector de caídas · Grupo 11</h1>
<div id="estado">...</div><p id="mensaje"></p>
<h2>Aceleración total en tiempo real (g)</h2>
<canvas id="grafica" width="860" height="220"></canvas>
<h2>Últimos eventos</h2>
<table><thead><tr><th>Fecha</th><th>Tipo</th><th>Detalle</th><th>g</th></tr></thead>
<tbody id="eventos"></tbody></table>
<script>
function dibujar(v){
  const c=document.getElementById('grafica'), g=c.getContext('2d');
  g.clearRect(0,0,c.width,c.height);
  const y=t=>c.height-(t/2.5)*c.height;
  g.strokeStyle='#bbb'; g.fillStyle='#666';
  [0.5,1,1.8].forEach(l=>{g.beginPath();g.moveTo(0,y(l));g.lineTo(c.width,y(l));g.stroke();g.fillText(l+' g',4,y(l)-3);});
  g.strokeStyle='#1565c0'; g.lineWidth=2; g.beginPath();
  v.forEach((t,i)=>{const x=i*c.width/200; i?g.lineTo(x,y(t)):g.moveTo(x,y(t));});
  g.stroke();
}
async function actualizar(){
  try{
    const d=await (await fetch('/api/estado')).json();
    const e=document.getElementById('estado'); e.textContent=d.sistema; e.className=d.sistema;
    document.getElementById('mensaje').textContent=d.mensaje;
    dibujar(d.lecturas);
    document.getElementById('eventos').innerHTML=d.eventos.map(v=>
      `<tr><td>${v.fecha}</td><td>${v.tipo}</td><td>${v.texto}</td><td>${v.total??''}</td></tr>`).join('');
  }catch(err){}
}
setInterval(actualizar,500); actualizar();
</script></body></html>"""