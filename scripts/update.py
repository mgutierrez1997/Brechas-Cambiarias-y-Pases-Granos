"""Actualiza data/fx.csv con los últimos cierres de CCL y MEP (Ámbito) y del A3500 (BCRA).

Reescribe los últimos DIAS_REVISION días para tomar correcciones de las fuentes.
Solo agrega días con A3500 publicado; si a un día le falta el MEP queda vacío.

Uso: python scripts/update.py [--desde AAAA-MM-DD]
"""
import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

import requests

DIAS_REVISION = 20
CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "fx.csv"
AMBITO = "https://mercados.ambito.com//dolarrava/{serie}/historico-general/{desde}/{hasta}"
BCRA = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/5"
HEADERS = {"User-Agent": "Mozilla/5.0 (brechas-cambiarias; +https://github.com/mgutierrez1997/Brechas-Cambiarias-y-Pases-Granos)"}


def ambito(serie: str, desde: dt.date, hasta: dt.date) -> dict[str, float]:
    url = AMBITO.format(serie=serie, desde=desde.isoformat(), hasta=hasta.isoformat())
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    out = {}
    for fecha, valor in r.json()[1:]:
        d, m, y = fecha.split("/")
        v = float(str(valor).replace(".", "").replace(",", "."))
        out[f"{y}-{m}-{d}"] = round(v, 2)
    return out


def a3500(desde: dt.date, hasta: dt.date) -> dict[str, float]:
    r = requests.get(BCRA, params={"desde": desde.isoformat(), "hasta": hasta.isoformat(), "limit": 3000},
                     headers=HEADERS, timeout=60)
    r.raise_for_status()
    out = {x["fecha"]: round(float(x["valor"]), 2) for x in r.json()["results"][0]["detalle"]}
    # completar con A3 los días que el BCRA todavía no publicó
    for f, v in a3500_a3(desde, hasta).items():
        if f not in out:
            out[f] = round(v, 2)
            print(f"  A3500 del {f} tomado de A3: {v:.2f}")
    return out


A3_SPOT = "https://apicem.matbarofex.com.ar/api/v2/spot-prices"


def a3500_a3(desde, hasta):
    """A3500 publicado por A3 Mercados (spot "BCRA"). Sale el mismo día; la API del BCRA a veces tarda 1 o 2 días."""
    out = {}
    try:
        r = requests.get(A3_SPOT, params={"spot": "BCRA", "from": desde.isoformat(), "to": hasta.isoformat(), "market": "ROFX",
                                          "pageSize": 5000, "page": 1}, headers=HEADERS, timeout=60)
        r.raise_for_status()
        for x in r.json().get("data") or []:
            if x.get("price"):
                out[x["dateTime"][:10]] = float(x["price"])
    except Exception as e:  # noqa: BLE001
        print(f"  A3500 de A3 no disponible: {e}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", help="fecha inicial a reescribir (AAAA-MM-DD)")
    args = ap.parse_args()

    with CSV_PATH.open(newline="") as fh:
        filas = {r["fecha"]: r for r in csv.DictReader(fh)}

    hoy = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).date()
    if args.desde:
        desde = dt.date.fromisoformat(args.desde)
    else:
        desde = dt.date.fromisoformat(max(filas)) - dt.timedelta(days=DIAS_REVISION)

    spot = a3500(desde, hoy)
    ccl = ambito("cl", desde, hoy)
    mep = ambito("mep", desde, hoy)

    nuevas = 0
    for fecha, s in spot.items():
        if fecha not in ccl:
            continue
        fila = {"fecha": fecha, "ccl": f"{ccl[fecha]:.2f}",
                "mep": f"{mep[fecha]:.2f}" if fecha in mep else "", "spot": f"{s:.2f}"}
        if filas.get(fecha) != fila:
            nuevas += 1
        filas[fecha] = fila

    with CSV_PATH.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["fecha", "ccl", "mep", "spot"], lineterminator="\n")
        w.writeheader()
        for fecha in sorted(filas):
            w.writerow(filas[fecha])

    ultimo = filas[max(filas)]
    print(f"Filas nuevas o corregidas: {nuevas}. Último dato: {ultimo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
