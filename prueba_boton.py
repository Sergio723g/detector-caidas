from gpiozero import Button, LED
from signal import pause

boton = Button(27)   # GPIO27 = pin 13 (cable blanco)
luz = LED(22)        # GPIO22 = pin 15 (cable amarillo)

def al_pulsar():
    print("¡Botón pulsado!")
    luz.on()

def al_soltar():
    print("Botón soltado")
    luz.off()

boton.when_pressed = al_pulsar
boton.when_released = al_soltar

print("Pulsa el botón. Ctrl+C para salir.")
try:
    pause()   # espera sin hacer nada hasta que pase algo
except KeyboardInterrupt:
    print("\nPrueba terminada.")