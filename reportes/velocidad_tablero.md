# Velocidad del tablero Olist

**Fecha:** 2026-12-16
**Alcance:** tablero Flask de `tablero/` (lectura del esquema `estrella` en Supabase).
**Regla respetada:** mismas rutas, mismo contrato JSON, mismas cifras y mismo diseño. Cero cambios en `Insumos/` y en `olist.duckdb`.

## 1. Resumen

| Prueba (carga completa: `/` + `/api/filtros` + `/api/datos`) | Antes (mediana) | Después, 1.ª visita (va a la base) | Después, 2.ª visita (caché) | Mejora 1.ª visita | Mejora con caché |
|---|---:|---:|---:|---:|---:|
| Sin filtros (Todos / Todos) | 8.141,0 ms | 1.537,6 ms | 29,5 ms | −81,1 % (5,3×) | −99,6 % (276×) |
| 2018 + SP | 5.266,4 ms | 1.479,0 ms | 28,7 ms | −71,9 % (3,6×) | −99,5 % (184×) |

- La primera visita de cada combinación de filtros sigue leyendo Supabase, pero ahora tarda ~1,5 s en lugar de 5–8 s.
- Las visitas siguientes dentro de los mismos 10 minutos se atienden desde la caché en memoria en ~30 ms, sin abrir conexión a la base.
- No se cambió ninguna cifra: los 112 paneles posibles (4 opciones de año × 28 opciones de estado) son idénticos al panel original, y las cifras de control coinciden al centavo.

## 2. Metodología de medición

- Aplicación real en local (`uv run python tablero/iniciar_local.py`, `http://127.0.0.1:5000`), medidas desde el cliente con peticiones HTTP reales (`urllib.request` + `time.perf_counter`).
- Dos pruebas por ronda, las mismas antes y después:
  1. Sin filtros: carga de `/`, `/api/filtros` y `/api/datos` (Todos / Todos).
  2. Filtro 2018 + SP: misma carga con `/api/datos?anio=2018&estado=SP`.
- Tres repeticiones por prueba; se informa la **mediana**. El detalle por consulta sale de las líneas `[velocidad] consulta ...` que el servidor escribe en cada ejecución.
- **Antes:** un calentamiento de cada prueba y luego 3 cargas cronometradas contra las consultas originales sobre `hechos_ventas` (sin resúmenes ni caché).
- **Después:** 3 corridas con el proceso reiniciado. En cada una se calienta solo `/api/filtros` y se mide:
  - **1.ª visita (fría):** el panel de esa combinación aún no está en caché, así que se ejecutan las 8 consultas de negocio contra Supabase. `/` y `/api/filtros` ya usan la caché de filtros (es el comportamiento normal tras la primera petición de cualquier ventana de 10 minutos).
  - **2.ª visita (caché):** recarga inmediata de la misma página; el panel se devuelve desde memoria sin abrir conexión.
- La caché se probó también contra el JSON de control (`datos_todos.json`, `datos_2018_sp.json`): las 3 corridas dieron `igual_base=True` e `igual_cache=True`. Las visitas en caché no ejecutaron **ninguna** consulta SQL (0 líneas `[velocidad] consulta`).
- Equipo: mismo PC, misma red y misma base Supabase para el antes y el después, el 2026-12-16.

## 3. Qué se hizo

### 3.1. Tablas resumen en `estrella` (`pipeline/06_resumenes_supabase.py`)

Script nuevo, re-ejecutable (`CREATE TABLE` + `INSERT` dentro de una única transacción con `CREATE OR REPLACE` de índices), que crea y carga 9 tablas en el esquema `estrella` de Supabase. No modifica las 6 tablas base.

| Tabla | Filas | Índices | Contenido |
|---|---:|---:|---|
| `resumen_indicadores` | 112 | 1 | Ventas, flete, pedidos, clientes, calificación promedio y % de tardanza para las 112 combinaciones de filtro (año × estado, año solo, estado solo y total) |
| `resumen_ventas_mes` | 559 | 2 | Ventas y pedidos distintos por año, mes y estado del cliente |
| `resumen_categorias` | 2.556 | 2 | Ventas por año, estado del cliente y categoría |
| `resumen_estados` | 102 | 2 | Clientes distintos y ventas por estado, con y sin año |
| `resumen_pagos` | 247 | 2 | Pedidos por año, estado y tipo de pago (universo con ítems, para consultas filtradas) |
| `resumen_pagos_todos` | 5 | 1 | Pedidos por tipo de pago sobre todos los pedidos con pago de `dim_pedido` (99.440, incluidos los 775 pedidos sin ítems); conserva la semántica original de pagos sin filtros |
| `resumen_entrega_mes` | 559 | 2 | Componentes aditivos: pedidos medidos, suma de días y pedidos tardíos por año, mes y estado |
| `resumen_satisfaccion` | 112 | 1 | Distribución de calificaciones 1–5 y promedios (general, a tiempo, tardío) para las 112 combinaciones |
| `resumen_vendedores` | 22.125 | 3 | Ventas y pedidos distintos por año, estado del cliente y vendedor |

Total: 26.377 filas resumen y 16 índices. El script se ejecutó dos veces seguidas sin errores (14,5 s la última).

Decisiones de exactitud:

- Las sumas de ventas, flete, días y pedidos son aditivas porque cada pedido pertenece a un único año, mes y estado del cliente. Los pedidos distintos nunca se cuentan dos veces (los pedidos con varios ítems se agregaron por `id_pedido` en el origen).
- Los **clientes distintos** no son aditivos entre celdas (un mismo cliente puede comprar en varios años o estados). Por eso `resumen_indicadores`, `resumen_estados` y `resumen_satisfaccion` ya traen precalculada cada combinación de filtro, incluidas las combinaciones donde no hay datos (celdas en cero o nulas, para no romper la respuesta).
- Las preguntas 4, 5 y 6 se calcularon por pedido (universo `DISTINCT id_pedido` unido a `dim_pedido`), nunca por ítem.
- `resumen_pagos` se separó de `resumen_pagos_todos` para reproducir el contrato de pagos sin filtros sin mezclar universos.

### 3.2. Consultas del tablero (`tablero/app/models/consultas.py`)

- Las 10 consultas (2 de filtros y 8 bloques del panel) ahora leen de las tablas `resumen_*`; no quedó ninguna consulta de negocio sobre `hechos_ventas` ni fue necesario ningún fallback a la tabla base.
- Las firmas de las funciones, los parámetros (`%(anio)s`, `%(estado)s`), el orden de las listas, los cálculos de porcentajes, truncados y advertencias se conservaron igual.
- `config.py` añade `TTL_CACHE_SEGUNDOS = 600`.

### 3.3. Caché en memoria de 10 minutos

- `listar_filtros()` guarda años y estados 600 s; `obtener_panel(anio, estado)` guarda el panel completo por combinación normalizada de filtros (mismo TTL).
- Usa `time.monotonic()` (reloj monotónico) y un `threading.Lock` para acceso seguro entre hilos. Las entradas vencidas se descartan al consultarlas o al guardar.
- Si el panel está en caché, **no se abre conexión** a Supabase. Si falta, se abre una sola conexión para la petición y se ejecutan las consultas con ella (una conexión por petición, `sslmode=require`, solo `SELECT` parametrizado, cierre garantizado).
- Se devuelven copias profundas para que un consumidor no pueda alterar la caché. Los errores no se guardan en caché.
- La primera petición de cada proceso paga el establecimiento de conexión/TLS contra Supabase (~150 ms extra en la línea de `salud`); es inevitable con una conexión por petición.

## 4. Exactitud de las cifras

Comparación exhaustiva contra el panel original ya verificado (snapshot de los 112 combos tomado antes del cambio):

- **112 combinaciones, 0 diferencias** (`comparar_todos.py`, 91,8 s). Incluye todos los años, todos los estados y las combinaciones vacías.
- Dos cargas HTTP por prueba en cada una de las 3 corridas posteriores: JSON idéntico al control salvo `meta.generado_en`.
- `GET /salud`: `ok: true`, `base_datos: disponible`, 15 tablas en `estrella` (6 base + 9 resumen), sin exponer credenciales.

Cifras de control comprobadas después del cambio:

| Indicador | Todos | 2018 | 2018 + SP |
|---|---:|---:|---:|
| Ventas | R$ 13.591.643,70 | R$ 7.386.050,80 | R$ 2.975.757,23 |
| Flete | R$ 2.256.599,44 | — | R$ 417.147,48 |
| Pedidos | 98.666 | — | 23.741 |
| Ticket promedio | R$ 137,75 | — | R$ 125,34 |
| Clientes | 95.420 | — | 23.184 |
| Calificación promedio | 4,10 | — | 4,20 |
| Entrega tardía | 6,77 % | — | 5,00 % |

## 5. Tiempos por consulta (mediana, ms, servidor)

| Consulta | Sin filtros: antes | Sin filtros: después | 2018 + SP: antes | 2018 + SP: después |
|---|---:|---:|---:|---:|
| `filtros.anios` | 142,9 | 102,7 | 138,4 | 102,7 |
| `filtros.estados` | 146,0 | 102,5 | 146,0 | 102,5 |
| `indicadores` | 1.010,9 | 98,4 | 357,6 | 101,5 |
| `ventas_por_mes` | 806,7 | 100,2 | 318,4 | 109,5 |
| `categorias` | 478,2 | 105,7 | 278,3 | 102,8 |
| `estados` | 982,2 | 102,6 | 365,2 | 98,9 |
| `pagos` | 130,4 | 103,2 | 228,6 | 101,5 |
| `entrega_por_mes` | 504,6 | 103,7 | 265,1 | 104,0 |
| `satisfaccion` | 415,2 | 104,6 | 227,7 | 104,6 |
| `vendedores` | 752,5 | 119,7 | 300,8 | 107,1 |

- Los tiempos de `filtros.*` del después corresponden solo al fallo de caché (primera petición de la ventana); en acierto no se ejecuta SQL. En la primera petición del proceso se suman ~150 ms de establecimiento de conexión.
- El piso de ~100 ms por consulta es la latencia de ida y vuelta a Supabase, no el costo de las tablas resumen.

## 6. Tiempos por petición HTTP (mediana, ms)

| Petición | Prueba | Antes | Después fría | Después en caché |
|---|---|---:|---:|---:|
| `GET /` | Todos | 925,7 | 28,2 | 12,7 |
| `GET /api/filtros` | Todos | 971,6 | 18,4 | 3,2 |
| `GET /api/datos` | Todos | 6.247,7 | 1.485,1 | 4,7 |
| **Carga completa** | **Todos** | **8.141,0** | **1.537,6** | **29,5** |
| `GET /` | 2018 + SP | 959,1 | 3,5 | 10,7 |
| `GET /api/filtros` | 2018 + SP | 944,1 | 14,9 | 16,0 |
| `GET /api/datos` | 2018 + SP | 3.363,1 | 1.451,8 | 3,5 |
| **Carga completa** | **2018 + SP** | **5.266,4** | **1.479,0** | **28,7** |

Tiempo registrado por el servidor para `/api/datos` (incluye conexión, consultas y armado del JSON):

| Prueba | Antes | Después fría | Después en caché |
|---|---:|---:|---:|
| Todos | 6.221,3 ms | 1.475,6 ms | 0,6 ms |
| 2018 + SP | 3.344,7 ms | 1.449,8 ms | 0,5 ms |

Desglose de la visita fría de ~1,5 s: ~0,6 s de apertura de la conexión (TLS + autenticación con el pooler de Supabase, una por petición), ~0,8 s de las 8 consultas secuenciales (~100 ms cada una) y el resto en armado de JSON/HTTP.

## 7. Archivos cambiados o creados

- **Nuevo:** `pipeline/06_resumenes_supabase.py` — crea y recarga las 9 tablas resumen y sus índices.
- **Nuevo:** `reportes/velocidad_tablero.md` — este informe.
- **Modificado:** `tablero/app/models/consultas.py` — SQL sobre tablas resumen y caché de 600 s para filtros y paneles.
- **Modificado:** `tablero/app/config.py` — constante `TTL_CACHE_SEGUNDOS = 600`.
- **Modificado:** `tablero/app/models/db.py` — registro `[velocidad]` por consulta (conexión única por petición).
- **Modificado:** `tablero/app/controllers/api.py` — registro `[velocidad]` del tiempo total de `/api/datos`.

Sin cambios en: rutas, plantillas, CSS/JS, contrato JSON, `requirements.txt`, `.env`, `Insumos/` y `olist.duckdb`.

## 8. Cómo reproducir

```powershell
uv run python pipeline/06_resumenes_supabase.py
uv run python tablero/iniciar_local.py
```

Abrir `http://localhost:5000`. La primera carga de una combinación de filtros consulta Supabase; las siguientes dentro de 10 minutos salen de la caché del proceso.

## 9. Límites conocidos

- La caché es por proceso: si se reinicia la app se vacía, y si se publica en Vercel cada instancia tiene su propia caché (las instancias en frío leen Supabase). Un cambio en los datos de Supabase tarda como máximo 10 minutos en verse con el proceso encendido.
- La caché no elimina el costo de la primera visita ni el piso de ~100 ms por consulta a Supabase; solo lo evita en aciertos y reduce las consultas base a tablas pequeñas con índices.
- Como el tablero es de solo lectura y las tablas resumen se recargan con el script 06, hay que volver a ejecutar `uv run python pipeline/06_resumenes_supabase.py` si se republica el esquema `estrella`.
