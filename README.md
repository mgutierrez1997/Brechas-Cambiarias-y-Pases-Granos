# Brechas cambiarias: CCL, MEP y Spot

Dashboard de las brechas entre los tipos de cambio de Argentina desde 2013:

- **CCL / MEP** (canje)
- **CCL / Spot**
- **MEP / Spot**

**Ver online:** https://mgutierrez1997.github.io/Brechas-Cambiarias-y-Pases-Granos/

## Qué muestra

- Último valor de cada brecha, variación contra un mes atrás y máximo histórico.
- Gráfico con vista **diaria, mensual y anual**, filtro de período y series que se pueden ocultar.
- Al tocar un punto del gráfico se ven las brechas y las cotizaciones de CCL, MEP y Spot de ese día (o el promedio del mes/año).
- **Hitos** numerados en el gráfico con los acontecimientos que explican las subas y compresiones de la brecha (cepos, devaluaciones, elecciones, cambios de régimen).
- Resumen anual con promedio, mínimo y máximo.

### Página "Granos y pases" (`granos.html`)

- Precio disponible Rosario de **soja, maíz, trigo y girasol** en USD/t, convertido al **A3500** del mismo día, con vista diaria, mensual y anual.
- **Curva de futuros actual** de A3 Mercados por grano, con el pase contra la posición anterior en **USD/t, % directo y TNA**, y contra el disponible.
- **Pases históricos** entre dos posiciones (por ejemplo soja mayo → julio): una línea por año según los días al vencimiento, en USD/t, % directo o TNA, con tabla del pase a 120, 60 y 30 días y al vencimiento.

### Página "Producción y exportación" (`produccion.html`)

- **Producción, exportación y molienda por campaña** de soja, maíz, trigo y girasol desde 2010/11, con la **proyección de la campaña nueva** (USDA PSD).
- **Valor de la cosecha** por campaña: producción a **FOB oficial** (dólares que mueve la cosecha), producción a **FAS teórico** (lo que cobra el productor en puerto) y la diferencia (**retenciones y gastos de exportación**), más el valor de lo exportado como grano.
- Tabla por campaña y grano con toneladas, precios promedio y valores.

### Página "Oferta y demanda mundial" (`mundo.html`)

- Balance mundial de soja, maíz y trigo: producción por país (EE.UU., Brasil, Argentina, China, UE, India, Rusia, Ucrania, Canadá, Australia, Paraguay según el grano), consumo, stock final y **relación stock/consumo** (con y sin China), con la proyección del USDA y una lectura del sesgo de precios por oferta y demanda.

## Fuentes

| Serie | Fuente |
|---|---|
| CCL y MEP | Valor de referencia diario de [Ámbito Financiero](https://www.ambito.com/contenidos/dolar.html) |
| Spot | Tipo de cambio mayorista Com. A3500, [API de estadísticas del BCRA](https://api.bcra.gob.ar) (variable 5) |
| Producción, exportación y molienda | USDA FAS, base [PSD](https://apps.fas.usda.gov/psdonline/) (Argentina; incluye proyección de la campaña nueva) |
| FOB oficial | Secretaría de Agricultura, API de precios FOB oficiales (un día por mes y posiciones a futuro) |
| FAS teórico | Secretaría de Agricultura, FAS teórico con derecho de exportación completo (promedio mensual en $/t, convertido al A3500) |
| Granos (disponible y futuros) | Precios de ajuste del [Centro de Estadísticas de Mercado de A3 Mercados](https://cem.matbarofex.com.ar) (desde 2020; girasol en pesos desde 03/2025) |

Brecha A / B = (A ÷ B − 1) × 100, con el cierre de cada día hábil con A3500 publicado. La serie de MEP de Ámbito arranca el 20/03/2020.

Granos en USD = precio disponible en pesos ÷ A3500. Pase: USD/t = posición 2 − posición 1; % directo = posición 2 ÷ posición 1 − 1; TNA = % directo × 365 ÷ días entre vencimientos (fin de mes de cada posición). En 2022–2023 la soja en USD muestra picos por los programas de "dólar soja": el precio en pesos se pagaba a un tipo de cambio especial.

## Estructura

```
index.html              dashboard de brechas (HTML + d3, sin build)
granos.html             granos en USD A3500, curva de futuros y pases
data/fx.csv             fecha, ccl, mep, spot
data/hitos.json         hitos del gráfico (id, fecha, tipo, titulo, detalle)
data/granos/            disponible.csv (fecha, grano, pesos, a3500, usd) y futuros.csv (ajustes por posición)
scripts/update.py       baja los últimos cierres y actualiza data/fx.csv
scripts/granos.py       baja disponible y futuros de A3 desde 2020 y el A3500
produccion.html         producción, exportación y valor de la cosecha por campaña
mundo.html              oferta y demanda mundial (producción por país, stock/consumo)
data/produccion/        psd.csv, fob.csv, fas.csv y la historia del FAS en pesos
scripts/produccion.py   baja USDA PSD, FOB y FAS oficiales y el A3500
.github/workflows/      actualización automática diaria (GitHub Actions)
```

## Actualización

Cuando el USDA publica una estimación nueva (informe WASDE, una vez por mes), la corrida que la detecta abre un *issue* en el repo con el resumen de los cambios (producción argentina y oferta/demanda mundial), y GitHub te avisa por mail.

El workflow **Actualizar datos** corre de lunes a viernes dos veces (hora de Buenos Aires): a las 19:10, después del cierre, y a las 10:30, para completar el día anterior si el BCRA publicó tarde el A3500. Actualiza brechas y granos y commitea los datos nuevos. También se puede correr a mano desde la pestaña *Actions → Actualizar datos → Run workflow*.

Para correrlo localmente:

```bash
pip install requests
python scripts/update.py            # últimos 20 días
python scripts/update.py --desde 2026-01-01
python scripts/granos.py            # granos y futuros desde 2020
```

Para agregar o editar hitos, modificá `data/hitos.json` (tipo: `suba`, `compresion` o `evento`).

## Ver localmente

```bash
python -m http.server
# abrir http://localhost:8000
```
