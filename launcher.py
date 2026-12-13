"""Point d'entrée de la version exécutable (PyInstaller) : démarre le serveur local et ouvre le navigateur.

Les données (instance/, tickets/) sont créées à côté de l'exécutable.
Variables facultatives : POS_HOST (défaut 127.0.0.1), POS_PORT (défaut 5000), POS_DATA_DIR.
"""
import os
import sys
import threading
import webbrowser

if getattr(sys, "frozen", False):
    os.environ.setdefault("POS_DATA_DIR", os.path.dirname(sys.executable))

from app import app  # noqa: E402  (après la définition de POS_DATA_DIR)


def main():
    host = os.environ.get("POS_HOST", "127.0.0.1")
    port = int(os.environ.get("POS_PORT", "5000"))
    url = f"http://{'localhost' if host in ('0.0.0.0', '127.0.0.1') else host}:{port}"
    print(f"Caisse Asso est lancée : {url}  (fermez cette fenêtre pour arrêter)")
    if os.environ.get("POS_NO_BROWSER") != "1":
        threading.Timer(1.5, webbrowser.open, args=[url]).start()
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
