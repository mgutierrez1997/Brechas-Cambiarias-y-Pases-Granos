"""Descarga precios de granos de A3 Mercados (ex Matba Rofex) y el A3500 del BCRA.

Genera:
  data/granos/disponible.csv  fecha, grano, pesos, a3500, usd   (disponible Rosario en $/t y su valor en USD al A3500)
  data/granos/futuros.csv     fecha, simbolo, grano, posicion, ajuste, interes_abierto   (futuros en USD/t, plaza Rosario)

Fuente: API pública del Centro de Estadísticas de Mercado de A3 (apicem.matbarofex.com.ar), disponible desde 2020.
Uso: python scripts/granos.py [--desde AAAA-MM-DD]
"""
import argparse
import csv
import datetime as dt
import re
import sys
import time
from pathlib import Path

import requests

API = "https://apicem.matbarofex.com.ar/api/v2/closing-prices"
BCRA = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/5"
OUT = Path(__file__).resolve().parent.parent / "data" / "granos"
HEADERS = {"User-Agent": "Mozilla/5.0 (brechas-cambiarias; +https://github.com/mgutierrez1997/Brechas-Cambiarias-y-Pases-Granos)"}
INICIO = dt.date(2020, 1, 1)

# grano -> (producto disponible en pesos, prefijo símbolo disponible, producto futuros USD, prefijo símbolo futuros)
GRANOS = {
    "soja": ("SOJ Pesos MATba", "SOJ.ROS.P/DIS", "SOJ Dolar MATba", "SOJ.ROS/"),
    "maiz": ("MAI Pesos MATba", "MAI.ROS.P/DIS", "MAI Dolar MATba", "MAI.ROS/"),
    "trigo": ("TRI Pesos MATba", "TRI.ROS.P/DIS", "TRI Dolar MATba", "TRI.ROS/"),
    "girasol": ("GIR ARS", "GIR.ROS.P/DIS", "GIR", "GIR.ROS/"),
}
POS_RE = re.compile(r"^[A-Z]{3}\.ROS/([A-Z]{3})(\d{2})$")


def get_json(url, params, tries=4):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=120)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            print(f"  reintento {i + 1} ({e})")
            time.sleep(3 * (i + 1))


def closing(product, desde, hasta, tipo=None):
    rows = []
    # de a un año para no pedir páginas gigantes
    y = desde.year
    while y <= hasta.year:
        a = max(desde, dt.date(y, 1, 1))
        b = min(hasta, dt.date(y, 12, 31))
        page = 1
        while True:
            params = {"product": product, "from": a.isoformat(), "to": b.isoformat(), "market": "ROFX",
                      "pageSize": 5000, "page": page, "sortDir": "ASC"}
            if tipo:
                params["type"] = tipo
            j = get_json(API, params)
            data = j.get("data") or []
            rows += data
            total = j.get("totalEntries") or 0
            if page * 5000 >= total or not data:
                break
            page += 1
        y += 1
    return rows


def a3500(desde, hasta):
    out = {}
    offset = 0
    while True:
        j = get_json(BCRA, {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "limit": 1000, "offset": offset})
        det = j["results"][0]["detalle"]
        for x in det:
            out[x["fecha"]] = float(x["valor"])
        if len(det) < 1000:
            break
        offset += 1000
    for f, v in a3500_a3(desde, hasta).items():
        out.setdefault(f, v)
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


def limpiar_disponible(disp, salto=0.15):
    """Un valor por día y grano (en el cambio de año conviven dos símbolos DIS) y sin saltos de un solo día."""
    out = []
    for grano in GRANOS:
        rows = sorted((r for r in disp if r["grano"] == grano), key=lambda r: r["fecha"])
        por_dia = {}
        for r in rows:
            por_dia.setdefault(r["fecha"], []).append(r)
        serie, prev = [], None
        for f in sorted(por_dia):
            cands = por_dia[f]
            if prev is not None and len(cands) > 1:
                cands.sort(key=lambda r: abs(float(r["pesos"]) / prev - 1))
            elegido = cands[0]
            serie.append(elegido)
            prev = float(elegido["pesos"])
        limpia = []
        for i, r in enumerate(serie):
            if 0 < i < len(serie) - 1:
                a, b, c = (float(serie[j]["pesos"]) for j in (i - 1, i, i + 1))
                if abs(b / a - 1) > salto and abs(b / c - 1) > salto:
                    print(f"  descarto {grano} {r['fecha']}: {b:.0f} (vecinos {a:.0f} / {c:.0f})")
                    continue
            limpia.append(r)
        out += limpia
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", default=INICIO.isoformat())
    args = ap.parse_args()
    desde = dt.date.fromisoformat(args.desde)
    hasta = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).date()
    OUT.mkdir(parents=True, exist_ok=True)

    print("A3500…")
    tc = a3500(desde, hasta)
    print(f"  {len(tc)} días")

    disp, fut = [], []
    for grano, (p_disp, s_disp, p_fut, s_fut) in GRANOS.items():
        print(f"{grano}: disponible…")
        for x in closing(p_disp, desde, hasta):
            if not x["symbol"].startswith(s_disp) or not x.get("settlement"):
                continue
            f = x["dateTime"][:10]
            pesos = float(x["settlement"])
            t = tc.get(f)
            disp.append({"fecha": f, "grano": grano, "pesos": f"{pesos:.0f}",
                         "a3500": f"{t:.4f}" if t else "", "usd": f"{pesos / t:.2f}" if t else ""})
        print(f"{grano}: futuros…")
        for x in closing(p_fut, desde, hasta, tipo="FUT"):
            s = x["symbol"]
            m = POS_RE.match(s)
            if not s.startswith(s_fut) or not m or not x.get("settlement"):
                continue
            fut.append({"fecha": x["dateTime"][:10], "simbolo": s, "grano": grano, "posicion": m.group(1) + m.group(2),
                        "ajuste": f"{float(x['settlement']):.2f}",
                        "interes_abierto": f"{float(x['openInterest'] or 0):.0f}"})
        print(f"  acumulado: {len(disp)} disponibles, {len(fut)} futuros")

    disp = limpiar_disponible(disp)
    disp.sort(key=lambda r: (r["fecha"], r["grano"]))
    fut.sort(key=lambda r: (r["fecha"], r["grano"], r["simbolo"]))
    with (OUT / "disponible.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["fecha", "grano", "pesos", "a3500", "usd"], lineterminator="\n")
        w.writeheader()
        w.writerows(disp)
    with (OUT / "futuros.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["fecha", "simbolo", "grano", "posicion", "ajuste", "interes_abierto"], lineterminator="\n")
        w.writeheader()
        w.writerows(fut)
    print(f"Listo: {len(disp)} filas de disponible, {len(fut)} de futuros. Último: {disp[-1] if disp else None}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
