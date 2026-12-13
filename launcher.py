"""Point d'entrée de la version exécutable (PyInstaller) : démarre le serveur local et ouvre le navigateur.

Les données (instance/, tickets/) sont créées à côté de l'exécutable.
Variables facultatives : POS_HOST (défaut 127.0.0.1), POS_PORT (défaut 5000), POS_DATA_DIR.
Option --lan : ouvre la caisse au réseau local pour l'utiliser depuis un téléphone ou une tablette (même Wi-Fi).
"""
import os
import sys
import threading
import webbrowser

if getattr(sys, "frozen", False):
    os.environ.setdefault("POS_DATA_DIR", os.path.dirname(sys.executable))

from app import app  # noqa: E402  (après la définition de POS_DATA_DIR)


def lan_address():
    """Adresse IP de cet ordinateur sur le réseau local (ou None)."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # aucun paquet n'est envoyé
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    lan = "--lan" in sys.argv
    host = "0.0.0.0" if lan else os.environ.get("POS_HOST", "127.0.0.1")
    port = int(os.environ.get("POS_PORT", "5000"))
    url = f"http://{'localhost' if host in ('0.0.0.0', '127.0.0.1') else host}:{port}"
    print(f"AssoPOS est lancée : {url}  (fermez cette fenêtre pour arrêter)")
    if host == "0.0.0.0":
        ip = lan_address()
        if ip:
            print(f"Depuis un téléphone ou une tablette sur le même Wi-Fi : http://{ip}:{port}")
        print("Si Windows demande d'autoriser l'accès réseau, acceptez pour les réseaux privés.")
    if os.environ.get("POS_NO_BROWSER") != "1":
        threading.Timer(1.5, webbrowser.open, args=[url]).start()
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
