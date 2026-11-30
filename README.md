# Brechas cambiarias: CCL, MEP y Spot

Dashboard de las brechas entre los tipos de cambio de Argentina desde 2013:

- **CCL / MEP** (canje)
- **CCL / Spot**
- **MEP / Spot**

**Ver online:** https://mgutierrez1997.github.io/Brechas-Cambiarias/

## Qué muestra

- Último valor de cada brecha, variación contra un mes atrás y máximo histórico.
- Gráfico con vista **diaria, mensual y anual**, filtro de período y series que se pueden ocultar.
- Al tocar un punto del gráfico se ven las brechas y las cotizaciones de CCL, MEP y Spot de ese día (o el promedio del mes/año).
- **Hitos** numerados en el gráfico con los acontecimientos que explican las subas y compresiones de la brecha (cepos, devaluaciones, elecciones, cambios de régimen).
- Resumen anual con promedio, mínimo y máximo.

## Fuentes

| Serie | Fuente |
|---|---|
| CCL y MEP | Valor de referencia diario de [Ámbito Financiero](https://www.ambito.com/contenidos/dolar.html) |
| Spot | Tipo de cambio mayorista Com. A3500, [API de estadísticas del BCRA](https://api.bcra.gob.ar) (variable 5) |

Brecha A / B = (A ÷ B − 1) × 100, con el cierre de cada día hábil con A3500 publicado. La serie de MEP de Ámbito arranca el 20/03/2020.

## Estructura

```
index.html              dashboard (HTML + d3, sin build)
data/fx.csv             fecha, ccl, mep, spot
data/hitos.json         hitos del gráfico (id, fecha, tipo, titulo, detalle)
scripts/update.py       baja los últimos cierres y actualiza data/fx.csv
.github/workflows/      actualización automática diaria (GitHub Actions)
```

## Actualización

El workflow **Actualizar datos** corre de lunes a viernes a las 19:10 (hora de Buenos Aires) y commitea los datos nuevos. También se puede correr a mano desde la pestaña *Actions → Actualizar datos → Run workflow*.

Para correrlo localmente:

```bash
pip install requests
python scripts/update.py            # últimos 20 días
python scripts/update.py --desde 2026-01-01
```

Para agregar o editar hitos, modificá `data/hitos.json` (tipo: `suba`, `compresion` o `evento`).

## Ver localmente

```bash
python -m http.server
# abrir http://localhost:8000
```
