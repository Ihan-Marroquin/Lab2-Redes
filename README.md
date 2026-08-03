# Laboratorio 2 - Detección y corrección de errores

El proyecto implementa un emisor en Node.js y un receptor en Python. Ambos se comunican por un socket TCP y mantienen separadas las funciones de aplicación, presentación, enlace, ruido y transmisión.

Se incluyeron dos esquemas:

- Hamming (12,8), capaz de corregir un bit alterado por bloque.
- CRC-32 con el polinomio `0x04C11DB7`, utilizado para detectar tramas alteradas.

## Estructura

```text
sender/sender.js       Emisor, codificación y simulación de ruido
receiver/receiver.py   Receptor, verificación y corrección
tests/                 Pruebas unitarias y de integración
tools/                 Scripts para escenarios, métricas y gráficas
results/               Resultados y evidencias de las pruebas
docs/                  Informe final en PDF y formato editable
```

## Ejecución local

Se necesita Node.js 18 o posterior y Python 3.10 o posterior. Primero se inicia el receptor:

```bash
python receiver/receiver.py --host 0.0.0.0 --port 5050
```

En otra terminal se ejecuta el emisor:

```bash
node sender/sender.js --host 127.0.0.1 --port 5050 --message "Redes confiables" --algorithm hamming --error-rate 0.01 --seed 2026
```

Para provocar errores específicos se usa `--flip` con posiciones de bits contadas desde 1:

```bash
node sender/sender.js --message "Prueba CRC" --algorithm crc32 --flip 7 --host 127.0.0.1
```

Si se omiten `--message` y `--algorithm`, el emisor los solicita de forma interactiva.

## Pruebas

```bash
node tests/test_sender.js
python -m unittest discover -s tests -p "test_receiver.py" -v
python -m unittest discover -s tests -p "integration_test.py" -v
```

Hamming (12,8) no incluye un bit de paridad global. Por esa razón corrige un error por bloque, pero dos errores dentro del mismo bloque pueden producir una corrección equivocada. CRC-32 detecta los errores probados, aunque no reconstruye el mensaje: cuando el residuo no es cero, la trama se descarta.
