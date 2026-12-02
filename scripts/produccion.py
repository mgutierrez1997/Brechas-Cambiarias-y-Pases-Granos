"""Producción y exportaciones de Argentina por campaña (USDA PSD) y precios FOB oficiales (MAGyP).

Genera:
  data/produccion/psd.csv   campana, grano, anio, produccion_t, exportacion_t, consumo_t, stock_final_t, estimacion
  data/produccion/fob.csv   mes (AAAA-MM), grano, fob_usd, tipo (spot = precio del mes, forward = posición futura del último FOB)

Fuentes:
  - USDA FAS, Production, Supply and Distribution (PSD), descarga completa en CSV.
  - Precios FOB oficiales de la Secretaría de Agricultura (API diaria), un día por mes.
Uso: python scripts/produccion.py
"""
import csv
import datetime as dt
import io
import sys
import time
import zipfile
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "data" / "produccion"
HEADERS = {"User-Agent": "Mozilla/5.0 (brechas-cambiarias; +https://github.com/mgutierrez1997/Brechas-Cambiarias-y-Pases-Granos)"}
PSD = {
    "grains": "https://apps.fas.usda.gov/psdonline/downloads/psd_grains_pulses_csv.zip",
    "oilseeds": "https://apps.fas.usda.gov/psdonline/downloads/psd_oilseeds_csv.zip",
}
COMMODITIES = {"Wheat": "trigo", "Corn": "maiz", "Oilseed, Soybean": "soja", "Oilseed, Sunflowerseed": "girasol"}
ATTRS = {"Production": "produccion_t", "Exports": "exportacion_t", "Domestic Consumption": "consumo_t",
         "Total Distribution": None, "Ending Stocks": "stock_final_t", "Crush": "molienda_t"}
DESDE = 2010
FOB_API = "https://www.magyp.gob.ar/sitio/areas/ss_mercados_agropecuarios/ws/ssma/precios_fob.php"
# prefijos NCM del grano a granel; se toma el menor precio entre las posiciones del prefijo
FOB_NCM = {"trigo": ("100199", "100190"), "maiz": ("100590",), "soja": ("120190", "120100"), "girasol": ("120600",)}


def get(url, params=None, tries=4, **kw):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=180, **kw)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            print(f"  reintento {i + 1}: {e}")
            time.sleep(4 * (i + 1))


def psd():
    filas = {}
    meta = {}
    for nombre, url in PSD.items():
        print(f"PSD {nombre}…")
        z = zipfile.ZipFile(io.BytesIO(get(url).content))
        csvname = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        with z.open(csvname) as fh:
            for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                if r["Country_Name"] != "Argentina" or r["Commodity_Description"] not in COMMODITIES:
                    continue
                attr = ATTRS.get(r["Attribute_Description"])
                y = int(r["Market_Year"])
                if not attr or y < DESDE:
                    continue
                grano = COMMODITIES[r["Commodity_Description"]]
                k = (y, grano)
                filas.setdefault(k, {"anio": y, "grano": grano})[attr] = round(float(r["Value"]) * 1000)
                meta[k] = f"{r['Calendar_Year']}-{int(r['Month']):02d}"
    out = []
    for (y, g), f in sorted(filas.items()):
        f["campana"] = f"{y}/{str(y + 1)[-2:]}"
        f["estimacion"] = meta[(y, g)]
        out.append(f)
    return out


def fob_dia(fecha):
    r = get(FOB_API, {"Fecha": fecha.strftime("%d/%m/%Y")}, tries=2)
    try:
        j = r.json()
    except ValueError:
        return []
    return (j.get("posts") or []) if isinstance(j, dict) else []


def precio_grano(posts, grano, y, m):
    """Menor precio entre las posiciones NCM del grano cuya ventana de embarque cubre el mes y/m."""
    cands = []
    for p in posts:
        if not str(p["posicion"]).startswith(FOB_NCM[grano]):
            continue
        a = int(p["añoDesde"]) * 12 + int(p["mesDesde"])
        b = int(p["añoHasta"]) * 12 + int(p["mesHasta"])
        if a <= y * 12 + m <= b:
            cands.append(float(p["precio"]))
    return min(cands) if cands else None


def fob():
    hoy = dt.date.today()
    filas = []
    y, m = DESDE, 1
    ultimo_posts, ultima_fecha = None, None
    while (y, m) <= (hoy.year, hoy.month):
        posts = []
        for d in range(15, 29):
            try:
                f = dt.date(y, m, d)
            except ValueError:
                break
            if f > hoy:
                break
            if f.weekday() >= 5:
                continue
            posts = fob_dia(f)
            if posts:
                break
        if not posts and (y, m) == (hoy.year, hoy.month):
            for d in range(min(14, hoy.day), 0, -1):
                f = dt.date(y, m, d)
                if f.weekday() < 5:
                    posts = fob_dia(f)
                    if posts:
                        break
        if posts:
            ultimo_posts, ultima_fecha = posts, f
            for g in FOB_NCM:
                p = precio_grano(posts, g, y, m)
                if p is not None:
                    filas.append({"mes": f"{y}-{m:02d}", "grano": g, "fob_usd": f"{p:.0f}", "tipo": "spot", "fecha_fob": f.isoformat()})
        else:
            print(f"  sin FOB para {y}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    # posiciones a futuro del último FOB publicado (hasta 18 meses)
    if ultimo_posts:
        yy, mm = hoy.year, hoy.month
        for _ in range(18):
            mm += 1
            if mm == 13:
                yy, mm = yy + 1, 1
            for g in FOB_NCM:
                p = precio_grano(ultimo_posts, g, yy, mm)
                if p is not None:
                    filas.append({"mes": f"{yy}-{mm:02d}", "grano": g, "fob_usd": f"{p:.0f}", "tipo": "forward", "fecha_fob": ultima_fecha.isoformat()})
    return filas


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p = psd()
    cols = ["campana", "grano", "anio", "produccion_t", "exportacion_t", "consumo_t", "molienda_t", "stock_final_t", "estimacion"]
    with (OUT / "psd.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(p)
    print(f"PSD: {len(p)} filas. Última: {p[-1] if p else None}")
    print("FOB oficiales…")
    f = fob()
    with (OUT / "fob.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["mes", "grano", "fob_usd", "tipo", "fecha_fob"], lineterminator="\n")
        w.writeheader()
        w.writerows(f)
    print(f"FOB: {len(f)} filas. Última: {f[-1] if f else None}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
