"""Fuseau horaire : la base stocke des dates UTC "naïves" (datetime.utcnow()).
Ces helpers convertissent depuis/vers l'heure locale du serveur (celle de
l'ordinateur qui fait tourner la caisse, DST compris) pour les affichages et
regroupements faits côté serveur (rapports par jour, CSV, PDF, historique)."""
import calendar
import time
from datetime import datetime, timedelta


def utc_to_local(dt):
    """datetime UTC naïf -> datetime local naïf."""
    if dt is None:
        return None
    return datetime.fromtimestamp(calendar.timegm(dt.timetuple())).replace(microsecond=dt.microsecond)


def local_to_utc(dt):
    """datetime local naïf -> datetime UTC naïf."""
    return datetime.utcfromtimestamp(time.mktime(dt.timetuple())).replace(microsecond=dt.microsecond)


def local_now():
    return datetime.now()


def local_day_range_utc(day_start_local, days=1):
    """[début, fin) en UTC naïf de `days` jours locaux à partir de minuit local."""
    start = day_start_local.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=days)
    return local_to_utc(start), local_to_utc(end)


def iso_utc(dt):
    """ISO 8601 explicite (suffixe Z) pour que les navigateurs ne lisent pas l'heure UTC comme locale."""
    return dt.isoformat() + "Z" if dt else None
