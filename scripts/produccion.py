"""Producción y exportaciones de Argentina por campaña (USDA PSD) y precios FOB oficiales (MAGyP).

Genera:
  data/produccion/psd.csv   campana, grano, anio, produccion_t, exportacion_t, consumo_t, stock_final_t, estimacion
  data/produccion/fob.csv   mes (AAAA-MM), grano, fob_usd, tipo (spot = precio del mes, forward = posición futura del último FOB)
  data/produccion/fas.csv   mes, grano, fas_pesos, a3500, fas_usd  (FAS teórico oficial, promedio mensual, convertido al A3500)

Usa además:
  data/produccion/fas_pesos_mensual.csv  historia del FAS teórico (promedios mensuales en $/t, desde 2010, exportada de la Secretaría)
  data/produccion/fas_pesos_diario.csv   FAS teórico diario que este script agrega cada día desde la página de precios oficial

Fuentes:
  - USDA FAS, Production, Supply and Distribution (PSD), descarga completa en CSV.
  - Precios FOB oficiales de la Secretaría de Agricultura (API diaria), un día por mes.
Uso: python scripts/produccion.py
"""
import csv
import datetime as dt
import io
import re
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
PRECIOS = "https://www.magyp.gob.ar/mercadosagropecuarios/precios.php"
BCRA = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/5"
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


PAISES = {
    "soja": ["Brazil", "United States", "Argentina", "China", "India", "Paraguay"],
    "maiz": ["United States", "China", "Brazil", "European Union", "Argentina", "Ukraine"],
    "trigo": ["European Union", "China", "India", "Russia", "United States", "Canada", "Australia", "Argentina"],
}
NOMBRES = {"Brazil": "Brasil", "United States": "Estados Unidos", "Argentina": "Argentina", "China": "China", "India": "India",
           "Paraguay": "Paraguay", "European Union": "Unión Europea", "Ukraine": "Ucrania", "Russia": "Rusia", "Canada": "Canadá",
           "Australia": "Australia"}
MUNDO_ATTRS = {"Production": "produccion_t", "Domestic Consumption": "consumo_t", "Ending Stocks": "stock_final_t",
               "Exports": "exportacion_t", "Imports": "importacion_t"}


def psd():
    """Devuelve (filas de Argentina, filas mundiales por país y total)."""
    filas, meta = {}, {}
    mundo = {}
    for nombre, url in PSD.items():
        print(f"PSD {nombre}…")
        z = zipfile.ZipFile(io.BytesIO(get(url).content))
        csvname = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        with z.open(csvname) as fh:
            for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                if r["Commodity_Description"] not in COMMODITIES:
                    continue
                y = int(r["Market_Year"])
                if y < DESDE:
                    continue
                grano = COMMODITIES[r["Commodity_Description"]]
                valor = round(float(r["Value"]) * 1000)
                pais = r["Country_Name"]
                # mundo: todos los países, sumados; detalle para los principales
                ma = MUNDO_ATTRS.get(r["Attribute_Description"])
                if ma and grano in PAISES:
                    tot = mundo.setdefault((y, grano, "Mundo"), {})
                    tot[ma] = tot.get(ma, 0) + valor
                    if pais == "China":
                        sc = mundo.setdefault((y, grano, "Mundo sin China"), {})
                        sc[ma] = sc.get(ma, 0)
                    else:
                        sc = mundo.setdefault((y, grano, "Mundo sin China"), {})
                        sc[ma] = sc.get(ma, 0) + valor
                    if pais in PAISES[grano]:
                        mundo.setdefault((y, grano, NOMBRES[pais]), {})[ma] = valor
                if pais != "Argentina":
                    continue
                attr = ATTRS.get(r["Attribute_Description"])
                if not attr:
                    continue
                k = (y, grano)
                filas.setdefault(k, {"anio": y, "grano": grano})[attr] = valor
                meta[k] = f"{r['Calendar_Year']}-{int(r['Month']):02d}"
    out = []
    for (y, g), f in sorted(filas.items()):
        f["campana"] = f"{y}/{str(y + 1)[-2:]}"
        f["estimacion"] = meta[(y, g)]
        out.append(f)
    mout = []
    for (y, g, pais), f in sorted(mundo.items()):
        mout.append({"campana": f"{y}/{str(y + 1)[-2:]}", "anio": y, "grano": g, "pais": pais, **f})
    return out, mout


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
    previo = OUT / "fob.csv"
    if previo.exists():
        # se reutilizan los meses cerrados; se vuelven a pedir los dos últimos y las posiciones a futuro
        corte = dt.date(hoy.year, hoy.month, 1) - dt.timedelta(days=32)
        corte_s = f"{corte.year}-{corte.month:02d}"
        with previo.open() as fh:
            for r in csv.DictReader(fh):
                if r["tipo"] == "spot" and r["mes"] < corte_s:
                    filas.append(r)
        if filas:
            y, m = corte.year, corte.month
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


def num(txt):
    return float(txt.replace(".", "").replace(",", "."))


def fas_diario():
    """Lee el FAS teórico del día desde la página de precios oficial y lo agrega a fas_pesos_diario.csv."""
    path = OUT / "fas_pesos_diario.csv"
    filas = {}
    if path.exists():
        with path.open() as fh:
            filas = {r["fecha"]: r for r in csv.DictReader(fh)}
    try:
        html = get(PRECIOS, tries=2).text
    except Exception as e:  # noqa: BLE001
        print(f"  no se pudo leer la página de precios: {e}")
        return filas
    texto = re.sub(r"<[^>]+>", " ", html)
    texto = re.sub(r"\s+", " ", texto)
    mf = re.search(r"Cotizaciones de granos a:\s*(\d{2})/(\d{2})/(\d{4})", texto)
    if not mf:
        print("  página de precios sin fecha reconocible")
        return filas
    fecha = f"{mf.group(3)}-{mf.group(2)}-{mf.group(1)}"
    fila = {"fecha": fecha}
    # la página muestra los granos en este orden (los nombres son imágenes): trigo, maíz, girasol, soja, sorgo, cebadas
    bloque = texto[mf.end():]
    pares = re.findall(r"FOB:\s*([\d.,]+)\s*USD/t\s*[^$]{0,40}?:\s*([\d.]+)\s*\$/t", bloque)
    for grano, (fob_txt, fas_txt) in zip(("trigo", "maiz", "girasol", "soja"), pares):
        fila[grano] = f"{num(fas_txt):.0f}"
    if len(fila) == 5:
        filas[fecha] = fila
        print(f"  FAS del {fecha}: {fila}")
    else:
        print(f"  FAS incompleto en la página: {fila}")
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["fecha", "trigo", "maiz", "soja", "girasol"], lineterminator="\n")
        w.writeheader()
        for f in sorted(filas):
            w.writerow(filas[f])
    return filas


def a3500_mensual(desde):
    tc = {}
    offset = 0
    while True:
        j = get(BCRA, {"desde": desde.isoformat(), "hasta": dt.date.today().isoformat(), "limit": 3000, "offset": offset}).json()
        det = j["results"][0]["detalle"]
        for x in det:
            tc.setdefault(x["fecha"][:7], []).append(float(x["valor"]))
        if len(det) < 3000:
            break
        offset += 3000
    hoy = dt.date.today()
    inicio_mes = dt.date(hoy.year, hoy.month, 1) - dt.timedelta(days=40)
    bcra_dias = set()
    j = get(BCRA, {"desde": inicio_mes.isoformat(), "hasta": hoy.isoformat(), "limit": 3000}).json()
    for x in j["results"][0]["detalle"]:
        bcra_dias.add(x["fecha"])
    for f, v in a3500_a3(inicio_mes, hoy).items():
        if f not in bcra_dias:
            tc.setdefault(f[:7], []).append(v)
    return {k: sum(v) / len(v) for k, v in tc.items()}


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


def fas():
    hist = {}
    with (OUT / "fas_pesos_mensual.csv").open() as fh:
        for r in csv.DictReader(fh):
            hist[r["mes"]] = {g: float(r[g]) for g in FOB_NCM}
    diario = fas_diario()
    por_mes = {}
    for f, r in diario.items():
        for g in FOB_NCM:
            if r.get(g):
                por_mes.setdefault(f[:7], {}).setdefault(g, []).append(float(r[g]))
    for mes, d in por_mes.items():
        if mes >= max(hist):  # el mes en curso y los siguientes salen del registro diario
            hist[mes] = {g: sum(v) / len(v) for g, v in d.items()}
    tc = a3500_mensual(dt.date(DESDE, 1, 1))
    filas = []
    for mes in sorted(hist):
        if mes not in tc:
            continue
        for g, v in hist[mes].items():
            filas.append({"mes": mes, "grano": g, "fas_pesos": f"{v:.0f}", "a3500": f"{tc[mes]:.4f}", "fas_usd": f"{v / tc[mes]:.1f}"})
    return filas


def leer_csv(path):
    if not path.exists():
        return []
    with path.open() as fh:
        return list(csv.DictReader(fh))


def novedades(arg_nuevo, mundo_nuevo):
    """Compara con los datos anteriores del USDA y, si cambiaron, escribe un resumen para avisar."""
    arg_viejo = {(r["anio"], r["grano"]): r for r in leer_csv(OUT / "psd.csv")}
    mundo_viejo = {(r["anio"], r["grano"], r["pais"]): r for r in leer_csv(OUT / "mundo.csv")}
    destino = OUT.parent.parent / "novedades_usda.md"
    if not arg_viejo or not mundo_viejo:
        return
    mt = lambda v: f"{int(v) / 1e6:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") if v not in (None, "") else "—"
    lineas = []
    ult = max(r["anio"] for r in arg_nuevo)
    campanas = sorted({r["anio"] for r in arg_nuevo if r["anio"] >= ult - 1})
    nombres = {"soja": "Soja", "maiz": "Maíz", "trigo": "Trigo", "girasol": "Girasol"}
    for anio in campanas:
        camp = f"{anio}/{str(anio + 1)[-2:]}"
        for r in arg_nuevo:
            if r["anio"] != anio:
                continue
            v = arg_viejo.get((str(anio), r["grano"]))
            for k, etiqueta in (("produccion_t", "producción"), ("exportacion_t", "exportación")):
                nuevo, viejo = r.get(k), (v or {}).get(k)
                if v and nuevo is not None and viejo not in (None, "") and int(viejo) != int(nuevo):
                    lineas.append(f"- Argentina · {nombres[r['grano']]} {camp}: {etiqueta} {mt(viejo)} → **{mt(nuevo)} Mt**")
        for r in mundo_nuevo:
            if r["anio"] != anio or r["pais"] != "Mundo":
                continue
            v = mundo_viejo.get((str(anio), r["grano"], "Mundo"))
            if not v:
                continue
            cambios = [k for k in ("produccion_t", "consumo_t", "stock_final_t") if v.get(k) not in (None, "") and r.get(k) is not None and int(v[k]) != int(r[k])]
            if cambios:
                su_v = f'{int(v["stock_final_t"]) / int(v["consumo_t"]) * 100:.1f}'.replace(".", ",")
                su_n = f'{r["stock_final_t"] / r["consumo_t"] * 100:.1f}'.replace(".", ",")
                lineas.append(f"- Mundo · {nombres[r['grano']]} {camp}: producción {mt(v['produccion_t'])} → **{mt(r['produccion_t'])} Mt**, "
                              f"consumo {mt(v['consumo_t'])} → **{mt(r['consumo_t'])} Mt**, stock/consumo {su_v}% → **{su_n}%**")
    if lineas:
        est = max(r["estimacion"] for r in arg_nuevo)
        texto = (f"El USDA publicó una estimación nueva (dato {est}). Cambios respecto de los datos anteriores del panel:\n\n" + "\n".join(lineas) +
                 "\n\nVer el panel: https://mgutierrez1997.github.io/Brechas-Cambiarias-y-Pases-Granos/mundo.html\n")
        destino.write_text(texto, encoding="utf-8")
        print("Novedades del USDA:\n" + texto)
    elif destino.exists():
        destino.unlink()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p, mundo = psd()
    novedades(p, mundo)
    with (OUT / "mundo.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["campana", "anio", "grano", "pais", "produccion_t", "consumo_t", "stock_final_t", "exportacion_t", "importacion_t"],
                           lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(mundo)
    print(f"Mundo: {len(mundo)} filas")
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
    print("FAS teórico…")
    fa = fas()
    with (OUT / "fas.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["mes", "grano", "fas_pesos", "a3500", "fas_usd"], lineterminator="\n")
        w.writeheader()
        w.writerows(fa)
    print(f"FAS: {len(fa)} filas. Última: {fa[-1] if fa else None}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
