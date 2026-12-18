from gpiozero import Buzzer

buzzer = Buzzer(17)   # GPIO17 = pin 11

print("Pitando 3 veces...")
buzzer.beep(on_time=0.2, off_time=0.2, n=3, background=False)
print("Listo. ¿Ha pitado?")