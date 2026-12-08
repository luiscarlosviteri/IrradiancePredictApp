"""Punto de entrada de desarrollo: python run.py (http://127.0.0.1:5000).

La app se crea dentro del bloque __main__ para que los procesos 'spawn' de los trabajos
no ejecuten la inicialización (marcado de trabajos huérfanos) al reimportar este archivo.
"""
from app import create_app

if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=5000, debug=app.config["DEBUG"], use_reloader=False)
