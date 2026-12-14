"""Point d'entrée de la version exécutable (PyInstaller) : démarre le serveur local et ouvre le navigateur.

Version Windows (exe) : application sans fenêtre de terminal, avec une icône dans la zone de notification
(clic droit : Ouvrir / Quitter), un journal `AssoPOS.log` à côté des données, et une seule copie à la fois
par dossier de données (relancer l'exe rouvre simplement la caisse déjà démarrée).
Depuis le code source (`python launcher.py`) : comportement console classique.

Les données (instance/, tickets/) sont créées à côté de l'exécutable.
Variables facultatives : POS_HOST, POS_PORT (défaut 5000), POS_DATA_DIR, POS_NO_BROWSER=1, POS_TRAY=1 (force l'icône).
L'ouverture au réseau local (téléphones, tablettes) se règle dans Paramètres de l'application.
"""
import hashlib
import json
import os
import socket
import sys
import threading
import time
import webbrowser

FROZEN = getattr(sys, "frozen", False)
WINDOWS = sys.platform == "win32"

if FROZEN:
    os.environ.setdefault("POS_DATA_DIR", os.path.dirname(sys.executable))
DATA_DIR = os.environ.get("POS_DATA_DIR") or os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(DATA_DIR, "AssoPOS.log")
STATE_PATH = os.path.join(DATA_DIR, "instance", "server.json")  # port/adresse de la copie en cours


def _setup_logging():
    """Sans fenêtre de terminal, print() et les erreurs n'ont nulle part où aller : on les écrit dans un journal."""
    if not FROZEN or (sys.stdout is not None and sys.stderr is not None and sys.stdout.isatty()):
        return
    try:
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 1_000_000:
            os.replace(LOG_PATH, LOG_PATH + ".old")
        log = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
        log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        sys.stdout = sys.stderr = log
    except OSError:
        pass


_setup_logging()

from app import app, lan_ip, listen_host  # noqa: E402  (après la définition de POS_DATA_DIR)

_mutex_handle = None  # garde le verrou "une seule copie" tant que le processus vit


def message_box(text, title="AssoPOS"):
    """Message à l'écran (utile sans console). Silencieux hors Windows."""
    if WINDOWS:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
        except Exception:
            pass
    else:
        print(f"{title} : {text}")


def acquire_single_instance(data_dir, wait_seconds=0):
    """True si cette copie est la seule pour ce dossier de données. Verrou Windows nommé (libéré à la fermeture).
    `wait_seconds` : attente de l'arrêt de la copie précédente (cas du redémarrage depuis les Paramètres)."""
    global _mutex_handle
    if not WINDOWS:
        return True
    import ctypes
    name = "Local\\AssoPOS-" + hashlib.sha1(os.path.abspath(data_dir).lower().encode()).hexdigest()[:16]
    deadline = time.time() + wait_seconds
    while True:
        handle = ctypes.windll.kernel32.CreateMutexW(None, False, name)
        if ctypes.windll.kernel32.GetLastError() != 183:  # 183 = ERROR_ALREADY_EXISTS
            _mutex_handle = handle
            return True
        ctypes.windll.kernel32.CloseHandle(handle)
        if time.time() >= deadline:
            return False
        time.sleep(0.3)


def free_port(start):
    """Premier port libre à partir de `start` (une autre application peut déjà occuper le 5000)."""
    for p in range(start, start + 20):
        with socket.socket() as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return start


def _write_state(port):
    try:
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump({"port": port, "pid": os.getpid()}, f)
    except OSError:
        pass


def _running_url():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            return f"http://localhost:{json.load(f)['port']}"
    except (OSError, ValueError, KeyError):
        return None


def _icon_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", "assopos.ico")


def run_tray(url, lan_url):
    """Icône de la zone de notification (bloque jusqu'à « Quitter »). Renvoie False si indisponible."""
    try:
        import pystray
        from PIL import Image
        image = Image.open(_icon_path())
    except Exception as e:  # pas d'icône possible : l'application tourne quand même
        print(f"Icône de notification indisponible : {e}")
        return False

    def open_app(icon=None, item=None):
        webbrowser.open(url)

    def quit_app(icon, item):
        icon.stop()

    items = [pystray.MenuItem("Ouvrir AssoPOS", open_app, default=True)]
    if lan_url:
        items.append(pystray.MenuItem(f"Téléphones/tablettes : {lan_url}", None, enabled=False))
    items += [pystray.Menu.SEPARATOR, pystray.MenuItem("Quitter AssoPOS", quit_app)]
    icon = pystray.Icon("AssoPOS", image, "AssoPOS", pystray.Menu(*items))
    app.config["TRAY_STOP"] = icon.stop

    def announce(ic):
        ic.visible = True
        print("Icône de la zone de notification affichée.")
        try:
            ic.notify(f"La caisse est prête : {url}\nClic droit sur cette icône pour quitter.", "AssoPOS")
        except Exception:
            pass

    icon.run(setup=announce)
    return True


def _serve(host, port):
    try:
        app.run(host=host, port=port, debug=False, threaded=True)
    except Exception as e:
        import traceback
        traceback.print_exc()
        message_box(f"AssoPOS n'a pas pu démarrer le serveur (port {port}) :\n{e}\n\nDétails : {LOG_PATH}")
        os._exit(1)


def main():
    wait = 15 if os.environ.get("POS_WAIT_PREVIOUS") == "1" else 0  # redémarrage depuis les Paramètres
    if FROZEN and not acquire_single_instance(DATA_DIR, wait):
        url = _running_url()
        if os.environ.get("POS_NO_BROWSER") == "1":
            return  # lancement automatique (tests, redémarrage) : rien à montrer
        if url:
            webbrowser.open(url)  # déjà lancée : on rouvre simplement la caisse
        else:
            message_box("AssoPOS est déjà ouverte (icône dans la zone de notification, près de l'horloge).")
        return

    host = listen_host()
    wanted = int(os.environ.get("POS_PORT", "5000"))
    port = free_port(wanted)
    if port != wanted:
        print(f"Le port {wanted} est déjà utilisé (une autre application, ou une autre copie d'AssoPOS) : AssoPOS utilise le port {port}.")
    app.config["LISTEN_HOST"], app.config["LISTEN_PORT"] = host, port
    _write_state(port)
    url = f"http://{'localhost' if host in ('0.0.0.0', '127.0.0.1') else host}:{port}"
    lan_url = f"http://{lan_ip()}:{port}" if host == "0.0.0.0" and lan_ip() else None
    tray = FROZEN or os.environ.get("POS_TRAY") == "1"
    print(f"AssoPOS est lancée : {url}" + ("" if tray else "  (Ctrl+C ou fermez cette fenêtre pour arrêter)"))
    if lan_url:
        print(f"Téléphones et tablettes du même Wi-Fi : {lan_url}")
    if os.environ.get("POS_NO_BROWSER") != "1":
        threading.Timer(1.5, webbrowser.open, args=[url]).start()

    if tray:
        threading.Thread(target=_serve, args=(host, port), daemon=True).start()
        if not run_tray(url, lan_url):
            while True:  # pas d'icône : le serveur continue, on reste en vie
                time.sleep(3600)
        os._exit(0)  # « Quitter » : les ventes sont déjà enregistrées à chaque requête
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        if FROZEN:
            message_box(f"AssoPOS a rencontré une erreur au démarrage :\n{e}\n\nDétails : {LOG_PATH}")
        raise
