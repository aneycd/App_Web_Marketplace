# Arquitectura del tablero analítico Olist

**Fecha:** 2026-12-09
**Autor:** subagente arquitecto (entrega "Arquitectura del tablero")
**Estado:** contrato cerrado y listo para backend y frontend.
**Fuentes:** `AGENTS.md` (sección "Tablero analítico Olist"), `reportes/plan_de_trabajo.md`, `reportes/publicacion_supabase.md`, `reportes/bitacora.md` y medición directa del esquema `estrella` publicado en Supabase (mismas cifras que `olist.duckdb`).

Este documento fija **qué** se construye, **dónde** y **qué datos cruzan** entre backend y frontend. No contiene lógica implementada, ni SQL ejecutable, ni HTML/CSS/JS: eso corresponde a los subagentes backend y frontend.

> **Actualización de velocidad (2026-12-16):** el contrato JSON, las rutas y las cifras no cambian. Las consultas de negocio ahora leen de 9 tablas `resumen_*` del esquema `estrella` (creadas por `pipeline/06_resumenes_supabase.py`) en lugar de consultar directamente `hechos_ventas`, y los filtros y paneles se cachean 600 s en memoria por proceso. Ver `reportes/velocidad_tablero.md`. Esto sustituye las secciones sobre SQL directo a `hechos_ventas` y la regla de "sin caché en memoria entre peticiones"; `/salud` informa las 15 tablas base del esquema (6 originales + 9 resumen).

---

## 1. Objetivo y límites

### 1.1. Qué hace el tablero

Un tablero web profesional en Python + Flask con arquitectura MVC que responde 7 preguntas de negocio sobre el marketplace Olist:

1. ¿Cuánto vendemos y cómo evolucionan las ventas mes a mes?
2. ¿Qué categorías concentran las ventas? (Pareto)
3. ¿En qué estados de Brasil están nuestros clientes?
4. ¿Cómo pagan los clientes?
5. ¿Entregamos a tiempo?
6. ¿Qué tan satisfechos quedan los clientes y cuánto pesa una entrega tardía?
7. ¿Quiénes son los vendedores que más venden?

Además muestra un bloque de **indicadores generales** (ventas, flete, pedidos, ticket promedio, clientes, calificación promedio y porcentaje de entrega tardía) y aplica **dos filtros globales**: año de la compra (Todos, 2016, 2017, 2018) y estado del cliente (Todos y cada UF). Todos los indicadores y gráficos responden a los filtros.

Se ejecuta de dos formas, con el mismo código:

- **Local:** `uv run python tablero/iniciar_local.py` → `http://localhost:5000`.
- **Publicado:** carpeta `tablero/` como proyecto de Vercel, con `DATABASE_URL` como variable de entorno.

### 1.2. Qué NO hace (límites duros)

| Límite | Detalle |
|---|---|
| No usa IA | No hay agentes, modelos ni llamadas a API de lenguaje dentro del tablero. |
| No escribe en la base | Solo `SELECT`. La conexión se abre con transacción de solo lectura. Ni `INSERT`, ni `UPDATE`, ni `DELETE`, ni DDL. |
| No lee `olist.duckdb` | Prohibido `duckdb` como librería y como archivo. La única fuente es Supabase (PostgreSQL). |
| No usa `pandas` | Ni en producción ni en scripts auxiliares del tablero. |
| No consulta `crudo` ni `limpio` | Solo el esquema `estrella`. `reportes/publicacion_supabase.md` confirma que `public` está vacío y que `estrella` es la capa publicada. |
| No opera el pipeline | No ejecuta los scripts de `pipeline/`, no muestra informes, no compite con `app/`. La app de pipeline vive en `app/` y **no se toca**. |
| No usa `pip` | Local con `uv`; Vercel con `requirements.txt` (solo 3 librerías). |
| No expone secretos | Ni la cadena, ni usuario, ni contraseña, ni el contenido de `.env`, ni el host, ni en pantalla, ni en logs, ni en JSON de error. |

---

## 2. Estructura de `tablero/` y responsabilidad de cada archivo

Todo vive dentro de `tablero/` para poder publicar esa carpeta sola en Vercel (Root Directory = `tablero`).

### 2.1. Árbol completo

```text
tablero/
├── README.md                          marcador: qué es la carpeta y cómo se publica
├── iniciar_local.py                   arranque local (uv run, puerto 5000)
├── requirements.txt                   dependencias de Vercel (3 librerías)
├── vercel.json                        rewrites y runtime de Vercel
├── api/
│   └── index.py                       entrypoint serverless: app = create_app()
└── app/
    ├── __init__.py                    fábrica create_app()
    ├── config.py                      lectura y validación de DATABASE_URL
    ├── models/
    │   ├── __init__.py                paquete de modelos
    │   ├── db.py                      conexión a Supabase (una por petición)
    │   └── consultas.py               una función por indicador y por pregunta
    ├── controllers/
    │   ├── __init__.py                paquete de controladores
    │   ├── tablero.py                 GET /
    │   ├── api.py                     GET /api/filtros, GET /api/datos
    │   └── salud.py                   GET /salud
    ├── views/
    │   └── templates/
    │       ├── base.html              esqueleto HTML común
    │       ├── index.html             página del tablero
    │       ├── error.html             página de error uniforme
    │       └── partials/              fragmentos reutilizables (vacía por ahora)
    └── static/
        ├── css/
        │   └── estilos.css            estilos
        └── js/
            ├── tablero.js             filtros, fetch, render del tablero
            └── graficos.js            construcción de los gráficos
```

### 2.2. Tabla de archivos

| Ruta | Capa | Responsabilidad (una línea) |
|---|---|---|
| `tablero/README.md` | Despliegue | Describe la carpeta, el arranque local y la publicación en Vercel. |
| `tablero/iniciar_local.py` | Despliegue | Carga el `.env`, llama a `create_app()` y sirve en `http://localhost:5000`. |
| `tablero/requirements.txt` | Despliegue | Declara **solo** `flask`, `psycopg2-binary` y `python-dotenv` para Vercel. |
| `tablero/vercel.json` | Despliegue | Envía todas las rutas a `api/index.py`, declara runtime Python y `maxDuration`. |
| `tablero/api/index.py` | Despliegue | Expone el objeto WSGI `app` que Vercel ejecuta (`from app import create_app`). |
| `tablero/app/__init__.py` | Configuración | Define `create_app()`: instancia Flask, fija `template_folder`/`static_folder`, registra los blueprints y configura el JSON (UTF-8, sin `NaN`). |
| `tablero/app/config.py` | Configuración | Lee `DATABASE_URL` (de entorno o de `.env`), detecta el marcador `PEGUE_AQUI_SU_CADENA` y expone constantes (timeout, límites de lista, moneda). |
| `tablero/app/models/__init__.py` | Modelo | Marca el paquete de modelos. |
| `tablero/app/models/db.py` | **Modelo** | Una conexión por petición a Supabase con `sslmode=require`, `RealDictCursor`, `statement_timeout` y cierre garantizado. Expone `get_connection()`, `consultar()`, `comprobar_conexion()` y las excepciones `ErrorConfiguracion` / `ErrorBaseDatos`. |
| `tablero/app/models/consultas.py` | **Modelo** | Una función por indicador y por pregunta de negocio, más el orquestador `obtener_panel(filtros)` y `listar_filtros()` / `validar_filtros()`. Solo `SELECT` parametrizado. |
| `tablero/app/controllers/__init__.py` | Controlador | Marca el paquete de controladores. |
| `tablero/app/controllers/tablero.py` | **Controlador** | Blueprint de la página: `GET /`; entrega el HTML con los filtros disponibles. |
| `tablero/app/controllers/api.py` | **Controlador** | Blueprint JSON: `GET /api/filtros` y `GET /api/datos`; valida parámetros y traduce excepciones a códigos HTTP. |
| `tablero/app/controllers/salud.py` | **Controlador** | `GET /salud`: comprueba la conexión y responde estado sin credenciales. |
| `tablero/app/views/templates/base.html` | **Vista** | Esqueleto común: `<head>`, cabecera, filtros, contenedores, carga de CSS/JS. |
| `tablero/app/views/templates/index.html` | **Vista** | Bloque de indicadores, las 7 secciones y el estado de carga/error. |
| `tablero/app/views/templates/error.html` | **Vista** | Página de error uniforme (código y mensaje, sin detalles técnicos ni credenciales). |
| `tablero/app/views/templates/partials/` | **Vista** | Carpeta para fragmentos reutilizables; el frontend decide qué añadir (por ejemplo `_indicadores.html`). |
| `tablero/app/static/css/estilos.css` | **Vista** | Hoja de estilos única del tablero. |
| `tablero/app/static/js/tablero.js` | **Vista** | Lee filtros, hace `fetch` a `/api/datos`, formatea números en pt-BR y pinta tarjetas y tablas. |
| `tablero/app/static/js/graficos.js` | **Vista** | Construye los gráficos a partir del mismo JSON, sin volver a consultar el servidor. |

**Regla de dependencia:** `controllers → models` y `controllers → views`. Los modelos **no** importan controladores ni plantillas. Las vistas **no** consultan la base ni contienen lógica de negocio: solo reciben datos por contexto (Jinja) o por `fetch` (JSON).

---

## 3. Rutas de Flask

### 3.1. Resumen

| # | Método | Ruta | Tipo de respuesta | Propósito |
|---|---|---|---|---|
| 1 | `GET` | `/` | HTML (`index.html`) | Página del tablero. |
| 2 | `GET` | `/api/filtros` | JSON | Años y estados disponibles para los filtros. |
| 3 | `GET` | `/api/datos` | JSON | Todos los indicadores y las 7 preguntas en una sola petición. |
| 4 | `GET` | `/salud` | JSON | Comprobación de conexión a Supabase sin credenciales. |
| 5 | `GET` | `/static/<path:filename>` | Estático | Ruta implícita de Flask para CSS/JS. No se implementa, la aporta `static_folder`. |

No existe ninguna otra ruta. Cualquier ruta no listada responde `404` (JSON en `/api/*`, HTML en el resto). Un método distinto del declarado responde `405`.

### 3.2. Detalle por ruta

#### 1) `GET /` — página del tablero

- **Parámetros:** ninguno. Los filtros se eligen en el cliente.
- **Qué entrega a la vista (contexto Jinja):**
  - `filtros`: `{"anios": [...], "estados": [...]}` con la misma forma que `/api/filtros`, para pintar los `<select>` desde el primer render.
  - `filtros_iniciales`: `{"anio": "Todos", "estado": "Todos"}`.
  - `error_inicial`: `null` o un mensaje corto y sin tecnicismos si la lista de filtros no se pudo leer (por ejemplo `"No se pudo leer la lista de filtros."`).
  - `moneda`: `"BRL"`.
- **Datos que NO entrega:** ni indicadores ni listas de negocio. El cuerpo del tablero lo pide `tablero.js` a `/api/datos` con `fetch`. Motivo: una sola fuente de verdad para los números y posibilidad de refrescar sin recargar la página.
- **Códigos:** `200` siempre que las plantillas carguen; `500` con `error.html` si falla el render. Si Supabase no responde, **igual responde 200** con `filtros` vacíos y `error_inicial` visible: la página debe abrir aunque la base esté caída, y `/salud` explica el estado.

#### 2) `GET /api/filtros`

- **Parámetros:** ninguno.
- **Qué entrega:**
  - `anios`: lista de `{"valor": "Todos"|"2016"|"2017"|"2018", "etiqueta": "Todos"|"2016"|...}` ordenada ascendente, con `"Todos"` primero. Se obtienen de los años reales presentes en `estrella.hechos_ventas.fecha_compra` (hoy: 2016, 2017, 2018).
  - `estados`: lista de `{"valor": "Todos"|"AC"…"TO", "etiqueta": "Todos"|"AC"…}` ordenada alfabéticamente, con `"Todos"` primero. Se obtienen de `estrella.dim_cliente.estado` (hoy: 27 UF).
  - `meta`: `{"generado_en": "<ISO-8601 UTC>", "moneda": "BRL", "anios": 3, "estados": 27, "advertencias": []}`.
- **Valores como texto:** `valor` es siempre `string` (los filtros viajan por query string); la conversión a número la hace el modelo al consultar.
- **Códigos:** `200`; `503` (`configuracion_incompleta` o `base_datos_no_disponible`); `500` (`consulta_fallida`).

#### 3) `GET /api/datos` — el payload del tablero

- **Parámetros opcionales:**
  - `anio` — `"Todos"` (por defecto) o un año disponible (`2016`, `2017`, `2018`).
  - `estado` — `"Todos"` (por defecto) o una UF de `dim_cliente.estado` (`SP`, `RJ`, …).
  - Ambos se pueden combinar: `/api/datos?anio=2018&estado=SP`.
  - Parámetros vacíos (`anio=`) se tratan como `"Todos"`. Parámetros repetidos: se usa el primero.
  - Se ignoran parámetros desconocidos (no rompen la petición y **no** se convierten en SQL: nunca se concatena texto del usuario).
- **Qué entrega:** un único objeto JSON con `indicadores`, `ventas_por_mes`, `categorias`, `estados`, `pagos`, `entrega_por_mes`, `satisfaccion`, `vendedores` y `meta` (contrato completo en la sección 4).
- **Una sola conexión y una sola respuesta:** las 9 ramas se resuelven dentro de la misma petición HTTP y la misma conexión, en secuencia, y se ensamblan en un solo JSON. El frontend nunca pide cada pregunta por separado.
- **Códigos:**
  - `200` — filtro válido (con o sin datos).
  - `400` — `parametro_invalido` (`anio` o `estado` fuera de la lista real).
  - `503` — `configuracion_incompleta` o `base_datos_no_disponible`.
  - `500` — `consulta_fallida` (error inesperado al consultar) o `interno`.
- **Cabeceras:** `Content-Type: application/json; charset=utf-8`, `Cache-Control: public, max-age=60, stale-while-revalidate=300` y `Vary: Accept-Encoding`.

#### 4) `GET /salud`

- **Parámetros:** ninguno.
- **Qué entrega** (sano):
  ```json
  {
    "ok": true,
    "base_datos": "disponible",
    "esquema": "estrella",
    "tablas": 6,
    "latencia_ms": 148,
    "generado_en": "2026-12-09T23:41:07Z"
  }
  ```
  `tablas` es el conteo de tablas base del esquema `estrella` (6). No se listan nombres de columnas ni datos.
- **Qué entrega** (enfermo): `503` con `{"ok": false, "base_datos": "no_disponible", "codigo": "base_datos_no_disponible", "generado_en": "..."}` o `{"ok": false, "base_datos": "sin_configurar", "codigo": "configuracion_incompleta", ...}`.
- **Prohibido en la respuesta:** cadena de conexión, host, puerto, usuario, contraseña, nombre real de la base, mensaje crudo de `psycopg2`, traza.
- **Cabeceras:** `Cache-Control: no-store`.
- **Ejecución:** una conexión, una consulta barata (`SELECT 1`) más el conteo de tablas, cierre inmediato.

### 3.3. Validación de `anio` y `estado` inválidos

**Decisión: responder `400` con código `parametro_invalido`.** Justificación:

1. Los dos filtros son listas cerradas y conocidas: el conjunto válido se obtiene de la base (`SELECT DISTINCT`) en la misma petición. Un valor fuera de esa lista solo puede venir de un enlace manipulado o de un error del frontend.
2. Devolver `200` con listas vacías oculta el fallo y produce un tablero "en cero" indistinguible de un filtro legítimo sin datos, lo que dificulta la depuración y la aceptación.
3. `400` es semánticamente correcto: el cliente envió una petición que no se puede atender con los recursos existentes.
4. El mensaje enumera los valores permitidos (sin datos sensibles), lo que hace el error autoexplicativo y accionable para el frontend.

**Caso distinto — filtro válido sin datos:** por ejemplo `anio=2016&estado=AC` puede no tener pedidos. Eso **no** es un error: responde `200` con ceros en los conteos y sumas, `null` en los promedios y porcentajes sin denominador, listas vacías y una advertencia en `meta.advertencias`. El frontend muestra "Sin datos para este filtro".

Reglas concretas de normalización:

| Entrada | Resultado |
|---|---|
| ausente o `""` | `"Todos"` |
| `"todos"`, `"TODOS"`, `" Todos "` | `"Todos"` (recorte de espacios y comparación sin distinguir mayúsculas) |
| `"2018"` (válido) | `2018` (entero) para la consulta |
| `"2019"`, `"abc"`, `"2018,5"` | `400 parametro_invalido` |
| `"sp"` (minúscula, UF existente) | `"SP"` (normaliza a mayúsculas) |
| `"XX"`, `"São Paulo"` | `400 parametro_invalido` |

### 3.4. Formato de error uniforme

Todas las respuestas de error de `/api/*` y `/salud` usan el mismo objeto:

```json
{
  "error": {
    "codigo": "parametro_invalido",
    "mensaje": "El año indicado no está disponible.",
    "detalle": {
      "parametro": "anio",
      "valor_recibido": "2019",
      "valores_permitidos": ["Todos", "2016", "2017", "2018"]
    }
  }
}
```

- `detalle` es opcional y **nunca** contiene credenciales, SQL ni trazas; como máximo el nombre del parámetro, el valor recibido y la lista de permitidos.
- Para las rutas HTML, `error.html` recibe `codigo` y `mensaje` y los pinta sin `detalle`.

Catálogo cerrado de códigos:

| Código | HTTP | Cuándo |
|---|---|---|
| `parametro_invalido` | 400 | `anio` o `estado` fuera de la lista real. |
| `no_encontrado` | 404 | Ruta inexistente. |
| `metodo_no_permitido` | 405 | Método distinto del declarado. |
| `configuracion_incompleta` | 503 | Falta `DATABASE_URL` o vale el marcador. |
| `base_datos_no_disponible` | 503 | No se pudo abrir la conexión o expiró. |
| `consulta_fallida` | 500 | Error al ejecutar una consulta. |
| `interno` | 500 | Cualquier otra excepción no prevista. |

Los mensajes van en español, sin jerga técnica y sin el texto original de la excepción (se registra en el log del servidor, redactado).

---

## 4. Contrato exacto del JSON de `/api/datos`

### 4.1. Reglas de serialización

- Los montos y ratios son **números JSON**, nunca cadenas formateadas. `13591643.70` se serializa como `13591643.7` (JSON no conserva ceros finales): el formato `R$ 13.591.643,70` es responsabilidad del frontend.
- Redondeo: montos a 2 decimales; porcentajes y promedios a 2 decimales.
- Prohibido `NaN` e `Infinity`: Flask se configura con `JSON_AS_ASCII = False` (equivalente moderno: `app.json.ensure_ascii = False`) y con un serializador que convierte `Decimal` a `float` y `NaN` a `null`.
- Fechas y horas en ISO-8601 UTC con sufijo `Z` (`generado_en`). Los datos del dataset son fechas sin zona horaria: no se convierten.
- Orden de las llaves de primer nivel (estable, útil para pruebas): `meta`, `indicadores`, `ventas_por_mes`, `categorias`, `estados`, `pagos`, `entrega_por_mes`, `satisfaccion`, `vendedores`.

### 4.2. Diccionario de llaves

| Llave | Tipo | Contenido |
|---|---|---|
| `meta` | objeto | Filtros aplicados, sello de tiempo, moneda, marcas de truncado, totales del universo y advertencias. |
| `indicadores` | objeto | 7 cifras grandes (sección 4.3). |
| `ventas_por_mes` | lista | Serie mensual de ventas, pedidos y ticket. |
| `categorias` | lista (≤10) | Top 10 de categorías con porcentaje y acumulado (Pareto). |
| `estados` | lista (≤10) | Top 10 de UF de clientes con clientes, ventas y porcentaje. |
| `pagos` | lista (≤5) | Tipos de pago con pedidos distintos y porcentaje. |
| `entrega_por_mes` | lista | Serie mensual de días de entrega y porcentaje tardío. |
| `satisfaccion` | objeto | Distribución 1..5 y promedios por puntualidad. |
| `vendedores` | lista (≤10) | Top 10 vendedores por ventas. |

### 4.3. `indicadores`

| Campo | Tipo | Unidad | Definición |
|---|---|---|---|
| `ventas` | number | R$ | `sum(precio)` del universo filtrado. |
| `flete` | number | R$ | `sum(flete)` del universo filtrado (aparte de las ventas). |
| `pedidos` | integer | pedidos | Pedidos distintos con al menos un ítem. |
| `ticket_promedio` | number \| null | R$ / pedido | `ventas / pedidos`; `null` si `pedidos = 0`. |
| `clientes` | integer | personas | `id_cliente_unico` distintos en el universo filtrado. |
| `calificacion_promedio` | number \| null | estrellas (1–5) | Promedio de `dim_pedido.calificacion` **por pedido**; `null` si ningún pedido tiene calificación. |
| `porcentaje_entrega_tardia` | number \| null | % | Pedidos tardíos / pedidos **con `dias_entrega`** × 100; `null` si no hay pedidos medidos. |

Ejemplo con filtro `Todos` / `Todos` (cifras reales del dataset publicado):

```json
{
  "ventas": 13591643.7,
  "flete": 2256599.44,
  "pedidos": 98666,
  "ticket_promedio": 137.75,
  "clientes": 95420,
  "calificacion_promedio": 4.1,
  "porcentaje_entrega_tardia": 6.77
}
```

### 4.4. `ventas_por_mes`

Lista de 24 elementos con filtro `Todos` (2016-09 … 2018-09), ordenada por `(anio, mes)` ascendente.

| Campo | Tipo | Unidad | Definición |
|---|---|---|---|
| `anio` | integer | año | Año de `fecha_compra`. |
| `mes` | integer | mes (1–12) | Mes de `fecha_compra`. |
| `etiqueta` | string | — | `"AAAA-MM"` con ceros a la izquierda (`"2017-03"`). |
| `ventas` | number | R$ | `sum(precio)` del mes. |
| `pedidos` | integer | pedidos | Pedidos distintos con ítems en el mes. |
| `ticket_promedio` | number \| null | R$ / pedido | `ventas / pedidos` del mes. |

Fragmento real (3 de 24 filas; el ejemplo completo existe en la base):

```json
[
  {"anio": 2017, "mes": 10, "etiqueta": "2017-10", "ventas": 664219.43, "pedidos": 4568, "ticket_promedio": 145.41},
  {"anio": 2017, "mes": 11, "etiqueta": "2017-11", "ventas": 1010271.37, "pedidos": 7451, "ticket_promedio": 135.59},
  {"anio": 2018, "mes": 8, "etiqueta": "2018-08", "ventas": 854686.33, "pedidos": 6452, "ticket_promedio": 132.47}
]
```

> Solo se devuelven meses con ventas. Consecuencia real: **no** existe `2016-11` (0 pedidos). El frontend no debe suponer meses contiguos.

### 4.5. `categorias` (Pareto)

Máximo 10 elementos, orden descendente por `ventas` y desempate por `categoria` ascendente. Con `Todos` son 74 categorías distintas en total (incluida `sin_categoria`), por lo que la lista se trunca y `meta.truncado.categorias = true`.

| Campo | Tipo | Unidad | Definición |
|---|---|---|---|
| `categoria` | string | — | Etiqueta a mostrar: `categoria_ingles` si existe; si no, `categoria` (`sin_categoria` para los 610 productos sin categoría). |
| `ventas` | number | R$ | `sum(precio)` de la categoría. |
| `porcentaje` | number | % | `ventas_categoria / ventas_totales × 100`. |
| `porcentaje_acumulado` | number | % | Suma corrida de `porcentaje` en el orden devuelto (Pareto). |

Ejemplo real (`Todos`):

```json
[
  {"categoria": "health_beauty", "ventas": 1258681.34, "porcentaje": 9.26, "porcentaje_acumulado": 9.26},
  {"categoria": "watches_gifts", "ventas": 1205005.68, "porcentaje": 8.87, "porcentaje_acumulado": 18.13},
  {"categoria": "bed_bath_table", "ventas": 1036988.68, "porcentaje": 7.63, "porcentaje_acumulado": 25.76},
  {"categoria": "sports_leisure", "ventas": 988048.97, "porcentaje": 7.27, "porcentaje_acumulado": 33.03},
  {"categoria": "computers_accessories", "ventas": 911954.32, "porcentaje": 6.71, "porcentaje_acumulado": 39.74},
  {"categoria": "furniture_decor", "ventas": 729762.49, "porcentaje": 5.37, "porcentaje_acumulado": 45.1},
  {"categoria": "cool_stuff", "ventas": 635290.85, "porcentaje": 4.67, "porcentaje_acumulado": 49.78},
  {"categoria": "housewares", "ventas": 632248.66, "porcentaje": 4.65, "porcentaje_acumulado": 54.43},
  {"categoria": "auto", "ventas": 592720.11, "porcentaje": 4.36, "porcentaje_acumulado": 58.79},
  {"categoria": "garden_tools", "ventas": 485256.46, "porcentaje": 3.57, "porcentaje_acumulado": 62.36}
]
```

Lectura de negocio: 10 de 74 categorías concentran **62,36 %** de las ventas.

### 4.6. `estados`

Máximo 10 elementos, orden descendente por `ventas`, desempate por `estado` ascendente. Con `Todos` hay 27 UF, así que se trunca (`meta.truncado.estados = true`).

| Campo | Tipo | Unidad | Definición |
|---|---|---|---|
| `estado` | string | — | UF del cliente (`dim_cliente.estado`). |
| `clientes` | integer | personas | `id_cliente_unico` distintos en esa UF. |
| `ventas` | number | R$ | `sum(precio)` de los pedidos de esa UF. |
| `porcentaje` | number | % | `ventas_uf / ventas_totales × 100`. |

Ejemplo real (`Todos`):

```json
[
  {"estado": "SP", "clientes": 39981, "ventas": 5202955.05, "porcentaje": 38.28},
  {"estado": "RJ", "clientes": 12303, "ventas": 1824092.67, "porcentaje": 13.42},
  {"estado": "MG", "clientes": 11178, "ventas": 1585308.03, "porcentaje": 11.66},
  {"estado": "RS", "clientes": 5249, "ventas": 750304.02, "porcentaje": 5.52},
  {"estado": "PR", "clientes": 4840, "ventas": 683083.76, "porcentaje": 5.03},
  {"estado": "SC", "clientes": 3513, "ventas": 520553.34, "porcentaje": 3.83},
  {"estado": "BA", "clientes": 3257, "ventas": 511349.99, "porcentaje": 3.76},
  {"estado": "DF", "clientes": 2062, "ventas": 302603.94, "porcentaje": 2.23},
  {"estado": "GO", "clientes": 1942, "ventas": 294591.95, "porcentaje": 2.17},
  {"estado": "ES", "clientes": 1956, "ventas": 275037.31, "porcentaje": 2.02}
]
```

Cobertura del top 10: **87,92 %** de las ventas.

### 4.7. `pagos`

Lista completa de tipos de pago presentes en `dim_pedido.tipo_pago_principal` (hoy 5 filas), orden descendente por `pedidos`, desempate por `tipo_pago` ascendente.

| Campo | Tipo | Unidad | Definición |
|---|---|---|---|
| `tipo_pago` | string | — | Valor tal cual del dataset: `credit_card`, `boleto`, `voucher`, `debit_card`, `not_defined`. |
| `pedidos` | integer | pedidos | Pedidos distintos cuyo tipo principal es ese. |
| `porcentaje` | number | % | `pedidos_tipo / pedidos_con_tipo × 100`. |

Ejemplo real (`Todos`):

```json
[
  {"tipo_pago": "credit_card", "pedidos": 74975, "porcentaje": 75.4},
  {"tipo_pago": "boleto", "pedidos": 19784, "porcentaje": 19.9},
  {"tipo_pago": "voucher", "pedidos": 3151, "porcentaje": 3.17},
  {"tipo_pago": "debit_card", "pedidos": 1527, "porcentaje": 1.54},
  {"tipo_pago": "not_defined", "pedidos": 3, "porcentaje": 0.0}
]
```

- Denominador: **99.440** pedidos con `tipo_pago_principal` no nulo (1 pedido sin pago queda fuera).
- `not_defined` se muestra tal cual; el tablero **no inventa** una etiqueta de negocio ni lo oculta.
- La suma de `porcentaje` es `100,01` por redondeo a dos decimales: se admite la banda `[99,95 ; 100,05]` (ver 4.11).

### 4.8. `entrega_por_mes`

Lista alineada con `ventas_por_mes` (mismos meses que tienen ventas), ordenada por `(anio, mes)`.

| Campo | Tipo | Unidad | Definición |
|---|---|---|---|
| `anio` | integer | año | Año de la compra. |
| `mes` | integer | mes (1–12) | Mes de la compra. |
| `etiqueta` | string | — | `"AAAA-MM"`. |
| `dias_promedio` | number \| null | días | `avg(dias_entrega)` de los pedidos medidos del mes; `null` si `pedidos_medidos = 0`. |
| `porcentaje_tardio` | number \| null | % | Pedidos tardíos / `pedidos_medidos` × 100; `null` si `pedidos_medidos = 0`. |
| `pedidos_medidos` | integer | pedidos | Pedidos distintos del mes con `dias_entrega IS NOT NULL`. |

Fragmento real (`Todos`; caso límite incluido):

```json
[
  {"anio": 2017, "mes": 11, "etiqueta": "2017-11", "dias_promedio": 15.07, "porcentaje_tardio": 12.4, "pedidos_medidos": 7288},
  {"anio": 2018, "mes": 3, "etiqueta": "2018-03", "dias_promedio": 16.24, "porcentaje_tardio": 18.96, "pedidos_medidos": 7003},
  {"anio": 2018, "mes": 8, "etiqueta": "2018-08", "dias_promedio": 7.66, "porcentaje_tardio": 6.19, "pedidos_medidos": 6351},
  {"anio": 2018, "mes": 9, "etiqueta": "2018-09", "dias_promedio": null, "porcentaje_tardio": null, "pedidos_medidos": 0}
]
```

`2018-09` tiene 1 pedido con ítems pero sin fecha de entrega: el mes aparece con `null` para no romper la alineación de la serie. `pedidos_medidos` **no** se suma a `indicadores.pedidos`.

### 4.9. `satisfaccion`

Objeto con la distribución por calificación y los promedios según puntualidad, todo **por pedido**.

| Campo | Tipo | Unidad | Definición |
|---|---|---|---|
| `distribucion` | lista de 5 | — | Siempre 5 entradas, `calificacion` 1..5 ascendente, con `pedidos` en 0 cuando no hay casos. |
| `distribucion[].calificacion` | integer | estrellas | 1, 2, 3, 4 o 5. |
| `distribucion[].pedidos` | integer | pedidos | Pedidos distintos con esa calificación. |
| `promedio` | number \| null | estrellas | Promedio sobre los pedidos con calificación; igual a `indicadores.calificacion_promedio`. |
| `promedio_a_tiempo` | number \| null | estrellas | Promedio de los pedidos **no** tardíos con calificación. |
| `promedio_tardio` | number \| null | estrellas | Promedio de los pedidos **tardíos** con calificación. |
| `pedidos_con_calificacion` | integer | pedidos | Denominador de los tres promedios. |

Ejemplo real (`Todos`):

```json
{
  "distribucion": [
    {"calificacion": 1, "pedidos": 10824},
    {"calificacion": 2, "pedidos": 3069},
    {"calificacion": 3, "pedidos": 8080},
    {"calificacion": 4, "pedidos": 19006},
    {"calificacion": 5, "pedidos": 56938}
  ],
  "promedio": 4.1,
  "promedio_a_tiempo": 4.23,
  "promedio_tardio": 2.27,
  "pedidos_con_calificacion": 97917
}
```

Lectura de negocio: una entrega tardía cuesta **1,96 estrellas** de promedio (4,23 → 2,27).

### 4.10. `vendedores`

Máximo 10 elementos, orden descendente por `ventas`, desempate por `id_vendedor` ascendente. Con `Todos` hay 3.095 vendedores, así que se trunca (`meta.truncado.vendedores = true`).

| Campo | Tipo | Unidad | Definición |
|---|---|---|---|
| `id_vendedor` | string | — | Clave de `dim_vendedor`. |
| `ciudad` | string | — | `dim_vendedor.ciudad` (minúsculas, tal como se normalizó). |
| `estado` | string | — | `dim_vendedor.estado` (UF del vendedor; **no** es el filtro de estado del cliente). |
| `ventas` | number | R$ | `sum(precio)` de los ítems del vendedor. |
| `pedidos` | integer | pedidos | Pedidos distintos del vendedor. |

Ejemplo real (`Todos`):

```json
[
  {"id_vendedor": "4869f7a5dfa277a7dca6462dcf3b52b2", "ciudad": "guariba", "estado": "SP", "ventas": 229472.63, "pedidos": 1132},
  {"id_vendedor": "53243585a1d6dc2643021fd1853d8905", "ciudad": "lauro de freitas", "estado": "BA", "ventas": 222776.05, "pedidos": 358},
  {"id_vendedor": "4a3ca9315b744ce9f8e9374361493884", "ciudad": "ibitinga", "estado": "SP", "ventas": 200472.92, "pedidos": 1806},
  {"id_vendedor": "fa1c13f2614d7b5c4749cbc52fecda94", "ciudad": "sumare", "estado": "SP", "ventas": 194042.03, "pedidos": 585},
  {"id_vendedor": "7c67e1448b00f6e969d365cea6b010ab", "ciudad": "itaquaquecetuba", "estado": "SP", "ventas": 187923.89, "pedidos": 982},
  {"id_vendedor": "7e93a43ef30c4f03f38b393420bc753a", "ciudad": "barueri", "estado": "SP", "ventas": 176431.87, "pedidos": 336},
  {"id_vendedor": "da8622b14eb17ae2831f4ac5b9dab84a", "ciudad": "piracicaba", "estado": "SP", "ventas": 160236.57, "pedidos": 1314},
  {"id_vendedor": "7a67c85e85bb2ce8582c35f2203ad736", "ciudad": "sao paulo", "estado": "SP", "ventas": 141745.53, "pedidos": 1160},
  {"id_vendedor": "1025f0e2d44d7041d6cf58b6550e0bfa", "ciudad": "sao paulo", "estado": "SP", "ventas": 138968.55, "pedidos": 915},
  {"id_vendedor": "955fee9216a65b617aa5c0531780ce60", "ciudad": "sao paulo", "estado": "SP", "ventas": 135171.7, "pedidos": 1287}
]
```

### 4.11. `meta`

| Campo | Tipo | Contenido |
|---|---|---|
| `anio` | string | Filtro aplicado tal como se normalizó: `"Todos"` o `"2018"`. |
| `estado` | string | Filtro aplicado: `"Todos"` o `"SP"`. |
| `generado_en` | string | ISO-8601 UTC con `Z`. |
| `moneda` | string | Siempre `"BRL"`. |
| `truncado` | objeto | `{"categorias": bool, "estados": bool, "pagos": bool, "vendedores": bool}` — `true` si la lista se recortó a su límite. |
| `totales` | objeto | `categorias_distintas` (74), `estados_distintos` (27), `tipos_pago_distintos` (5), `meses_con_ventas` (24) — del universo filtrado. |
| `advertencias` | lista de string | Mensajes para mostrar; puede ser `[]`. |

Advertencias que el backend debe emitir (reglas cerradas, sin texto libre improvisado):

1. Si alguna lista se truncó: `"Las listas de categorías, estados y vendedores muestran el top 10; el total se indica en meta.totales."` (menciona solo las listas truncadas).
2. Si `anio = "Todos"`: `"Los meses de 2016 y 2018 tienen muy pocos pedidos; no extrapolar tendencias desde los extremos de la serie."`
3. Si `pedidos = 0`: `"No hay pedidos para el filtro seleccionado."`
4. Si `pedidos > 0` y `porcentaje_entrega_tardia` es `null`: `"Ningún pedido del filtro tiene fecha de entrega registrada."`

Ejemplo de `meta` con `Todos`:

```json
{
  "anio": "Todos",
  "estado": "Todos",
  "generado_en": "2026-12-09T23:41:07Z",
  "moneda": "BRL",
  "truncado": {"categorias": true, "estados": true, "pagos": false, "vendedores": true},
  "totales": {"categorias_distintas": 74, "estados_distintos": 27, "tipos_pago_distintos": 5, "meses_con_ventas": 24},
  "advertencias": [
    "Las listas de categorías, estados y vendedores muestran el top 10; el total se indica en meta.totales.",
    "Los meses de 2016 y 2018 tienen muy pocos pedidos; no extrapolar tendencias desde los extremos de la serie."
  ]
}
```

### 4.12. Ejemplo con filtro (`anio=2018&estado=SP`)

```json
{
  "meta": {
    "anio": "2018",
    "estado": "SP",
    "generado_en": "2026-12-09T23:44:12Z",
    "moneda": "BRL",
    "truncado": {"categorias": true, "estados": false, "pagos": false, "vendedores": true},
    "totales": {"categorias_distintas": 72, "estados_distintos": 1, "tipos_pago_distintos": 4, "meses_con_ventas": 9},
    "advertencias": [
      "Las listas de categorías y vendedores muestran el top 10; el total se indica en meta.totales."
    ]
  },
  "indicadores": {
    "ventas": 2975757.23,
    "flete": 417147.48,
    "pedidos": 23741,
    "ticket_promedio": 125.34,
    "clientes": 23184,
    "calificacion_promedio": 4.2,
    "porcentaje_entrega_tardia": 5.0
  }
}
```

Con este filtro, `estados` devuelve una sola entrada (`SP`, 100 %) y `meta.truncado.estados = false`. Los números de `categorias_distintas` y `meses_con_ventas` son los del universo filtrado, no los del dataset completo; el backend los calcula, no los fija a mano.

### 4.13. Garantías numéricas verificables

1. **Reconciliación de ventas:** `sum(ventas de ventas_por_mes) = indicadores.ventas` exacto al centavo. Con `Todos`: 13.591.643,70.
2. **Reconciliación de pedidos:** `indicadores.pedidos = sum(pedidos de ventas_por_mes)`. Con `Todos`: 98.666. Se cumple porque cada pedido tiene todos sus ítems en un solo mes (una compra = una fecha) y los pedidos se cuentan distintos en ambos lados.
3. **Ticket:** `ticket_promedio = ventas / pedidos` en `indicadores` y en cada fila mensual, salvo `pedidos = 0` (→ `null`).
4. **Pareto:** `porcentaje_acumulado` es monótono no decreciente; su último valor coincide con la suma de los `porcentaje` de la lista; el acumulado de la última fila es la cobertura del top 10 (62,36 % en categorías, 87,92 % en estados).
5. **Porcentajes:** sobre la distribución **completa** suman 100 con banda `[99,95 ; 100,05]` por redondeo; sobre una lista truncada suman menos de 100 y ese valor es la cobertura.
6. **Sin duplicar pedidos:** `indicadores.pedidos`, `pagos[].pedidos`, `ventas_por_mes[].pedidos`, `entrega_por_mes[].pedidos_medidos`, `satisfaccion.pedidos_con_calificacion`, `satisfaccion.distribucion[].pedidos` y `vendedores[].pedidos` se calculan siempre sobre pedidos distintos. La suma de `distribucion[].pedidos` = `pedidos_con_calificacion` = 97.917 con `Todos`.
7. **Coherencia interna:** `satisfaccion.promedio = indicadores.calificacion_promedio`; `sum(flete)` no está incluido en `ventas`; `flete ≤ ventas` siempre.
8. **Filtros:** cualquier cifra de `/api/datos?anio=2018` es ≤ la misma cifra con `anio=Todos` (monotonía de sumas y conteos), y `anio=2018&estado=SP` ≤ `anio=2018`.
9. **Formato:** ningún `NaN`, `Infinity`, `null` en conteos ni en sumas, ni cadenas con formato monetario.

---

## 5. Qué tabla y columnas del esquema estrella usa cada pregunta

### 5.1. Bloques reutilizables

**Universo filtrado (`pedidos_filtrados`)** — el mismo para las 9 ramas:

- Desde `estrella.hechos_ventas h`.
- Unión con `estrella.dim_cliente c` por `c.id_cliente = h.id_cliente` (1:1: `id_cliente` es la clave de `dim_cliente`; no multiplica filas).
- Predicado de año sobre `h.fecha_compra` (columna `DATE`, con índice `idx_hechos_ventas_fecha_compra`): se expresa como rango `[1 de enero del año, 1 de enero del año siguiente)` para que el índice se use; nunca `extract(year from …) = …` en el `WHERE`.
- Predicado de estado sobre `c.estado` (comparación exacta con la UF validada).
- Resultado: `DISTINCT id_pedido`.

**Hechos filtrados** — `hechos_ventas h` unida al universo por `id_pedido`; aporta `precio`, `flete`, `id_pedido`, `id_cliente`, `id_producto`, `id_vendedor`, `fecha_compra`.

**Pedidos filtrados con atributos de pedido** — universo `DISTINCT id_pedido` unido a `dim_pedido p` por `p.id_pedido`. `dim_pedido` tiene grano de pedido (99.441 filas, clave única), así que la unión **no** duplica. Es la única vía admitida para las preguntas 4, 5 y 6.

Ninguna consulta del tablero usa `crudo`, `limpio`, `olist.duckdb` ni `public`. `dim_fecha` existe pero **no se usa**: `hechos_ventas.fecha_compra` ya es `DATE` y añadir esa unión sería un coste sin beneficio.

### 5.2. Tabla por pregunta

| Bloque | Tablas | Columnas | Uniones | Fórmula |
|---|---|---|---|---|
| **Indicadores — ventas / flete / pedidos** | `hechos_ventas` | `precio`, `flete`, `id_pedido` | — | `sum(precio)`; `sum(flete)`; `count(distinct id_pedido)` |
| **Indicadores — clientes** | `hechos_ventas` + `dim_cliente` | `id_cliente`, `id_cliente_unico` | `dim_cliente.id_cliente = hechos_ventas.id_cliente` | `count(distinct id_cliente_unico)` |
| **Indicadores — calificación y tardanza** | `hechos_ventas` + `dim_pedido` | `calificacion`, `dias_entrega`, `entrega_tardia` | `dim_pedido.id_pedido = pedidos_filtrados.id_pedido` | `avg(calificacion)`; `count(entrega_tardia) / count(dias_entrega)` |
| **P1 — ventas por mes** | `hechos_ventas` | `fecha_compra`, `precio`, `id_pedido` | — | agrupar por año y mes de `fecha_compra`; `sum(precio)`, `count(distinct id_pedido)` |
| **P2 — categorías (Pareto)** | `hechos_ventas` + `dim_producto` | `precio`, `categoria`, `categoria_ingles` | `dim_producto.id_producto = hechos_ventas.id_producto` (1:1) | `sum(precio)` por categoría; porcentaje sobre `sum(precio)` total; acumulado corrido |
| **P3 — estados de clientes** | `hechos_ventas` + `dim_cliente` | `estado`, `id_cliente_unico`, `precio` | `dim_cliente.id_cliente = hechos_ventas.id_cliente` (1:1) | `count(distinct id_cliente_unico)`, `sum(precio)` por `estado` |
| **P4 — pagos** | `dim_pedido` + universo | `tipo_pago_principal`, `id_pedido` | `dim_pedido.id_pedido = pedidos_filtrados.id_pedido` | `count(distinct id_pedido)` por tipo; porcentaje sobre pedidos con tipo no nulo |
| **P5 — entrega por mes** | `dim_pedido` + universo (`fecha_compra` de hechos) | `dias_entrega`, `entrega_tardia`, `fecha_compra` | `dim_pedido.id_pedido = pedidos_filtrados.id_pedido` | `avg(dias_entrega)`, tardíos / `count(dias_entrega)`, agrupado por año-mes de compra |
| **P6 — satisfacción** | `dim_pedido` + universo | `calificacion`, `entrega_tardia` | `dim_pedido.id_pedido = pedidos_filtrados.id_pedido` | conteo de pedidos por `calificacion` 1..5; `avg(calificacion)` global, de tardíos y de no tardíos |
| **P7 — vendedores** | `hechos_ventas` + `dim_vendedor` | `id_vendedor`, `ciudad`, `estado`, `precio`, `id_pedido` | `dim_vendedor.id_vendedor = hechos_ventas.id_vendedor` (1:1) | `sum(precio)`, `count(distinct id_pedido)` por vendedor; top 10 |
| **Filtros** | `hechos_ventas`, `dim_cliente` | `fecha_compra` (años), `estado` (UF) | — | `distinct` ordenado |

### 5.3. Reglas de aplicación de filtros (obligatorias)

1. **Un solo universo:** las 9 ramas parten del mismo `pedidos_filtrados`. No se permite que una rama ignore un filtro "porque no le afecta": si un pedido queda fuera por año o por estado, no aporta a **ninguna** cifra.
2. **Año:** `hechos_ventas.fecha_compra` en el rango del año. Se aplica antes de cualquier agregación. El año del pedido es el de la compra; `dim_pedido` no tiene fecha.
3. **Estado:** `dim_cliente.estado` del **cliente del pedido** (nunca `dim_vendedor.estado`). Un pedido tiene un solo cliente, así que filtrar por estado no cambia el conteo de pedidos.
4. **Preguntas 4, 5 y 6 por pedido:** primero se obtiene la lista de `id_pedido` distintos con los filtros aplicados; después se une con `dim_pedido`. Nunca se une `dim_pedido` a `hechos_ventas` sin deduplicar primero: un pedido con 21 ítems contaría 21 veces.
5. **Tardanza y días de entrega:** denominador `count(pedidos con dias_entrega IS NOT NULL)`. Los 2.190 pedidos del universo con ítems que no tienen `dias_entrega` no entran en esos promedios ni porcentajes, pero sí en ventas, pedidos y clientes.
6. **Clientes:** el `count(distinct id_cliente_unico)` requiere la unión con `dim_cliente`. No se puede obtener de `hechos_ventas`, que solo tiene `id_cliente` (99.441 valores, uno por pedido): usarlo daría 99.441 en lugar de 95.420.
7. **Sin fan-out:** `order_items`/`payments`/`reviews` ya fueron agregados a grano de pedido en la capa estrella (`dim_pedido`). El tablero **no** vuelve a agregar esos orígenes ni toca `limpio`.
8. **Parámetros:** `anio` y `estado` viajan como parámetros `%s`; el predicado del filtro ausente se anula con `NULL` tipado (`%(anio)s::integer IS NULL OR …`). Nunca se concatena el valor recibido.

---

## 6. Modelo de datos y conexión (`db.py`, `config.py`, `consultas.py`)

### 6.1. `config.py`

- Carga `.env` con `python-dotenv`: primero `tablero/.env`, luego el `.env` de la raíz del proyecto (`../.env`). El primero que exista gana. En Vercel no hay `.env`: manda la variable de entorno del proyecto.
- Expone `DATABASE_URL` ya validada y constantes: `TIMEOUT_CONEXION = 5 s`, `TIMEOUT_CONSULTA = 8 s`, `LIMITE_LISTA = 10`, `MONEDA = "BRL"`, `ESQUEMA = "estrella"`.
- **Marcadores inválidos:** cadena vacía, ausente, o que contenga `PEGUE_AQUI_SU_CADENA` (comparación sin distinguir mayúsculas). En ese caso lanza `ErrorConfiguracion` con el mensaje `"Falta configurar DATABASE_URL."` y **nunca** incluye el valor leído.
- No escribe en `.env`, no lo reescribe, no lo crea.

### 6.2. `db.py` — contrato

| Elemento | Firma / comportamiento |
|---|---|
| `ErrorConfiguracion` | Excepción propia; se traduce a `503 configuracion_incompleta`. |
| `ErrorBaseDatos` | Excepción propia; se traduce a `503 base_datos_no_disponible`. |
| `get_connection()` | **Context manager** que abre `psycopg2.connect(dsn, cursor_factory=RealDictCursor, connect_timeout=5, application_name="olist_tablero", options="-c default_transaction_read_only=on -c statement_timeout=8000")`, entrega la conexión y la cierra en `finally`. |
| `consultar(sql, params=None)` | Abre conexión, ejecuta **un** `SELECT` parametrizado con `%s`, devuelve `list[dict]` y cierra. |
| `consultar_uno(sql, params=None)` | Igual, devuelve el primer `dict` o `None`. |
| `comprobar_conexion()` | `SELECT 1` + conteo de tablas base del esquema `estrella`; devuelve `{"ok": bool, "tablas": int, "latencia_ms": int}` sin datos de conexión. |
| `_dsn_seguro()` | Toma `DATABASE_URL`, añade `sslmode=require` **solo si falta** (respetando la query existente) y devuelve la cadena en memoria. Nunca se registra ni se devuelve al exterior. |

Reglas de conexión:

1. **Una conexión por petición.** `/api/datos` abre una sola conexión y ejecuta las 9 ramas en secuencia con cursores nuevos; al terminar, cierra. Nada de conexión global, ni módulo-level, ni `pool` persistente entre invocaciones.
2. **Cierre garantizado:** `try/finally` o `with closing(...)`. Un `return` temprano no puede dejar la conexión abierta.
3. **Solo lectura:** `default_transaction_read_only=on` en la sesión; además, por convención, ninguna función de `consultas.py` contiene otra cosa que `SELECT`/`WITH`. Prohibido `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, `ALTER`, `TRUNCATE`.
4. **Parámetros:** siempre `%s` (o `%(nombre)s`) con la tupla/dict de valores. Prohibido `f-string`, `.format()`, `%` de Python o concatenación con datos de la petición.
5. **Sin sentencias preparadas:** nada de `PREPARE`, ni `psycopg2.sql` dinámico. `psycopg2` interpola en el cliente; el SQL es constante por función.
6. **`RealDictCursor`** en todas las consultas para devolver diccionarios con nombres de columna.
7. **Timeouts:** `connect_timeout=5`, `statement_timeout=8000 ms`, `idle_in_transaction_session_timeout` alineado. Una consulta lenta falla con error controlado antes de que Vercel mate la función.
8. **SSL:** `sslmode=require` obligatorio en local y en Vercel. Si la cadena trae otro `sslmode`, se respeta el de la cadena; si no trae ninguno, se añade `require`.
9. **Redacción:** cualquier mensaje de `psycopg2` que llegue a un log o a un JSON pasa por un filtro que sustituye la cadena completa, el usuario y la contraseña por `***`.
10. **Sin estado en disco:** no se escriben cachés, archivos ni `.json` en tiempo de ejecución. El sistema de archivos de Vercel es de solo lectura y las funciones son efímeras.

### 6.3. `consultas.py` — funciones y responsabilidades

| Función | Devuelve | Ramas que cubre |
|---|---|---|
| `listar_filtros()` | `{"anios": [...], "estados": [...]}` | Años de `hechos_ventas` y UF de `dim_cliente`. |
| `validar_filtros(anio, estado, permitidos)` | `(anio_normalizado, estado_normalizado)` o lanza `ParametroInvalido` | Normalización y validación contra la lista real. |
| `obtener_indicadores(con, filtros)` | `dict` | 7 cifras de `indicadores`. |
| `ventas_por_mes(con, filtros)` | `list` | P1. |
| `ventas_por_categoria(con, filtros)` | `list` (≤10) + totales | P2. |
| `clientes_por_estado(con, filtros)` | `list` (≤10) + totales | P3. |
| `pagos_por_tipo(con, filtros)` | `list` | P4. |
| `entrega_por_mes(con, filtros)` | `list` | P5. |
| `satisfaccion(con, filtros)` | `dict` | P6. |
| `top_vendedores(con, filtros)` | `list` (≤10) + totales | P7. |
| `obtener_panel(filtros)` | `dict` completo del contrato | Orquesta: abre **una** conexión, valida, llama a las 8 funciones anteriores, calcula `meta` y devuelve. |

`obtener_panel` es la única función que el controlador `api.py` necesita para `/api/datos`. Los controladores **no** construyen SQL ni calculan porcentajes.

---

## 7. Local vs Vercel

### 7.1. Local

- **Arranque:** `uv run python tablero/iniciar_local.py` desde la raíz, o `uv run python iniciar_local.py` desde `tablero/`.
- Carga `.env` de `tablero/` o de la raíz (sección 6.1), crea la app con `create_app()` y sirve en `http://localhost:5000`.
- `debug=False` y recargador desactivado (se parece a producción; sin trazas en pantalla).
- Dependencias ya declaradas en `pyproject.toml` (`flask`, `psycopg2-binary`, `python-dotenv`); si falta alguna, se instala con `uv add`. **Nunca `pip`.**
- No se necesita `vercel.json`, ni `api/index.py`, ni `requirements.txt` para el uso local: son artefactos de despliegue.

### 7.2. Vercel

| Pieza | Contenido |
|---|---|
| **Root Directory** | `tablero` (el proyecto se publica solo con esa carpeta). No se publica la raíz. |
| `api/index.py` | `from app import create_app` y `app = create_app()`. Vercel detecta el objeto WSGI `app`. Si el import no resuelve la raíz del proyecto, el backend puede añadir el directorio padre a `sys.path` antes del import (detalle de implementación permitido). |
| `vercel.json` | Reescritura de todas las rutas a `/api/index.py` (`{"source": "/(.*)", "destination": "/api/index.py"}`), `functions` con runtime Python (por ejemplo `python3.12`) y `maxDuration` (30 s como techo declarado; el backend lo baja si el plan lo recorta a 10 s). |
| `requirements.txt` | **Solo** `flask`, `psycopg2-binary`, `python-dotenv`. Prohibido `duckdb`, `pandas`, `markdown`, `gunicorn` u otros. |
| Variable de entorno | `DATABASE_URL` se define en el panel de Vercel (Settings → Environment Variables) para Production y Preview. Nunca en el repositorio ni en `.env` versionado. |
| Build | Sin paso de compilación: Vercel instala `requirements.txt` y ejecuta la función. |

Advertencias de plataforma:

1. **Sistema de archivos de solo lectura:** no se escriben logs, cachés ni archivos temporales en el proyecto. Todo lo que no sea `SELECT` a Supabase debe vivir en memoria de la invocación.
2. **Funciones efímeras:** cada invocación puede ser un proceso nuevo. Prohibido cachear la conexión en una variable global, programar hilos o guardar estado entre peticiones. Si se añade caché, debe ser en memoria y con fecha de expiración corta, o mejor ninguna.
3. **Cold start:** la primera petición tras inactividad paga el arranque de Python + TLS. Por eso el frontend hace **una** llamada a `/api/datos` y no 8.
4. **`/salud`** debe funcionar igual en Vercel: no usa disco ni variables de estado.
5. **Estáticos:** los sirve Flask desde `app/static` a través de la función. Vercel los cachea por `Cache-Control`, que el backend debe fijar para CSS/JS.

---

## 8. Riesgos y decisiones

| Riesgo | Impacto | Decisión / mitigación |
|---|---|---|
| **Latencia del pooler de Supabase** (~80–150 ms por round trip) | 8–9 consultas pueden sumar 1–2 s | Una sola petición `/api/datos` con **una** conexión y cursores secuenciales; sin llamadas por pregunta desde el navegador. Si se mide > 2,5 s, el backend puede consolidar ramas que compartan CTE (por ejemplo indicadores + P1, o P5 + P6), siempre que las cifras no cambien. |
| **Límite de conexiones del pooler** | Errores de conexión bajo concurrencia | Una conexión por petición y cierre inmediato; nunca conexión global; `connect_timeout=5`. El tablero es de un solo usuario: no se necesita pool propio. |
| **Timeout de Vercel** | 504 con JSON roto | `statement_timeout=8000` por consulta y `maxDuration` acorde; el controlador atrapa y responde `503/500` con el formato de error uniforme. |
| **Caché HTTP** | Datos obsoletos tras republicar | `/api/datos` y `/api/filtros`: `max-age=60` + `stale-while-revalidate=300`. `/salud`: `no-store`. Si el usuario republica la estrella, la espera máxima es 1 minuto. |
| **Tamaño del JSON** | Respuesta pesada | ~10–15 KB con `Todos` (24 + 24 filas de series y cuatro listas de 10). Las series no se filtran en el servidor: el cliente filtra si necesita. No se envían series completas por categoría ni por vendedor. |
| **Orden inestable** | Gráficos y tablas que cambian entre peticiones | `ORDER BY` explícito con desempate por etiqueta o clave en **todas** las listas (ver 4.4–4.10). |
| **División por cero** | `NaN`/`Infinity` en JSON | Ratios y promedios → `null` si el denominador es 0 (`ticket_promedio`, `porcentaje_entrega_tardia`, `dias_promedio`, `porcentaje_tardio`, promedios de calificación). Conteos y sumas → `0`. Prohibido `NaN`. |
| **`Decimal` de psycopg2** | Error de serialización | El modelo convierte `Decimal` a `float` con 2 decimales antes de `jsonify`. Precisión suficiente: los totales (~1,4 × 10⁷) están muy por debajo de 2⁵³. |
| **Filtro válido sin datos** | Tablero vacío confuso | `200` con ceros, `null` y `meta.advertencias`; el frontend muestra "Sin datos para este filtro" y no un error. |
| **Diferencias de redondeo** | Porcentajes que no suman 100,00 | Banda `[99,95 ; 100,05]`; no se "ajusta" una fila a mano para forzar 100,00 (sería un dato inventado). |
| **`not_defined` en pagos** | Categoría técnica visible | Se muestra tal cual y se explica en la interfaz; no se traduce ni se descarta (son 3 pedidos). |
| **Categorías sin traducción** | Etiquetas en portugués/sin categoría | `categoria` = `categoria_ingles` si existe; si no, `categoria`; `sin_categoria` se muestra como "Sin categoría" en el frontend. |
| **Tails de la serie temporal** | Interpretación errónea de 2016/2018 | Advertencia obligatoria en `meta.advertencias` y nota visible en el gráfico de ventas. |
| **Secretos en errores** | Fuga de credenciales | Redacción centralizada en `db.py`; los controladores nunca imprimen `str(exc)`; `/salud` no devuelve host ni cadena. |
| **Rutas estáticas en Vercel** | CSS/JS con 404 | La reescritura manda todo a Flask y Flask sirve `/static/...`; el frontend verifica en producción, no solo en local. |

---

## 9. Criterios de aceptación verificables

### 9.1. Backend

1. `uv run python tablero/iniciar_local.py` levanta el tablero en `http://localhost:5000` sin errores y sin leer `olist.duckdb`.
2. `GET /salud` responde `200` con `{"ok": true, ...}`, `tablas: 6` y **ninguna** de estas cadenas en el cuerpo: `postgres://`, `postgresql://`, `pooler`, `password`, el usuario de la base, el host o un fragmento de la cadena.
3. `GET /salud` con `DATABASE_URL` inválida (prueba con una variable temporal, nunca mostrando el valor) responde `503`, `{"ok": false}` y el código `configuracion_incompleta` o `base_datos_no_disponible`.
4. `GET /api/filtros` devuelve exactamente 3 años (2016, 2017, 2018) y 27 UF, con `"Todos"` como primera opción en ambas listas.
5. `GET /api/datos` sin parámetros devuelve `ventas = 13591643.7`, `pedidos = 98666`, `clientes = 95420`, `flete = 2256599.44`, `ticket_promedio = 137.75` y `sum(ventas_por_mes) = 13591643.7` (diferencia 0,00).
6. `GET /api/datos?anio=2018&estado=SP` devuelve `ventas = 2975757.23`, `pedidos = 23741`, `clientes = 23184`, `ticket_promedio = 125.34`, `calificacion_promedio = 4.2`, `porcentaje_entrega_tardia = 5.0`, `meta.anio = "2018"` y `meta.estado = "SP"`.
7. `GET /api/datos?anio=2019` y `GET /api/datos?estado=XX` responden `400` con `error.codigo = parametro_invalido` y `error.detalle.valores_permitidos`; no devuelven datos parciales.
8. `GET /api/datos?anio=2016&estado=AC` (filtro válido sin datos) responde `200`, conteos en `0`, ratios en `null`, listas vacías y `meta.advertencias` con "No hay pedidos…".
9. Todas las respuestas JSON cumplen el contrato de la sección 4: llaves exactas, tipos exactos, sin `NaN`, sin cadenas monetarias, listas ordenadas y truncadas a 10 donde corresponde.
10. Las garantías 4.13 se verifican con una prueba automática: reconciliación de ventas y pedidos, monotonía del acumulado, suma de `distribucion[].pedidos`, igualdad de `satisfaccion.promedio` con `indicadores.calificacion_promedio`.
11. Ninguna consulta del código menciona `crudo`, `limpio`, `duckdb`, `pandas` ni `public.`; una búsqueda de texto en `tablero/` no encuentra esas cadenas en el código de producción.
12. `db.py` abre y cierra una conexión por petición: se comprueba que tras 20 peticiones seguidas no quedan conexiones abiertas (`pg_stat_activity`) ni crece la memoria de forma anómala.
13. `requirements.txt` contiene exactamente 3 líneas útiles (`flask`, `psycopg2-binary`, `python-dotenv`) y ninguna de `duckdb`/`pandas`.
14. Un error de base simulado (contraseña incorrecta en una variable temporal) produce `503` con el formato uniforme y **sin** el texto de `psycopg2` ni la cadena.

### 9.2. Frontend

1. La página abre en `http://localhost:5000` con los dos filtros poblados desde el primer render, sin parpadeo de listas vacías.
2. Al cambiar año o estado se hace **una** petición a `/api/datos` con ambos parámetros y se refrescan los siete bloques y los indicadores.
3. Los siete bloques son visibles y rotulados con la pregunta de negocio; el de categorías muestra el acumulado (Pareto) y el de vendedores muestra ciudad y UF.
4. Los números se muestran en formato brasileño: `R$ 13.591.643,70`, `6,77 %`, `4,10`, `12,5 días`. Los miles con punto y los decimales con coma.
5. Un valor `null` se muestra como "—" y nunca como `NaN`, `None` o `0` engañoso. Un filtro sin datos muestra "Sin datos para este filtro" y las advertencias de `meta`.
6. El estado de carga y el error de red son visibles; si `/api/datos` devuelve `400`, se muestra el mensaje de `error.mensaje` y se restauran los filtros anteriores.
7. Las listas truncadas se rotulan "Top 10 de 74" / "Top 10 de 27" / "Top 10 de 3.095" usando `meta.totales`.
8. Las plantillas no contienen SQL, ni cálculo de porcentajes, ni acceso a la base: solo pintan datos recibidos.
9. Se revisa a resolución de portátil (1366×768) sin desbordes ni texto ilegible; los gráficos son legibles en blanco y negro (no dependen solo del color).
10. En producción (Vercel) el CSS y el JS cargan con `200` y el tablero es idéntico al local.

---

## 10. Decisiones abiertas que el backend debe conocer

1. **Consolidación de consultas:** la arquitectura fija 9 ramas y una conexión. Si la latencia supera 2,5 s, el backend puede fusionar ramas que compartan el mismo CTE; **no** puede cambiar las definiciones de negocio ni el contrato JSON.
2. **`calificacion_promedio` es por pedido, no por ítem.** Un cálculo directo sobre `hechos_ventas` unida a `dim_pedido` da 4,03; el correcto es 4,10. Es el error más probable de esta entrega.
3. **Denominador de tardanza:** pedidos con `dias_entrega` (96.476 con `Todos`), no todos los pedidos (98.666). Por eso el indicador es 6,77 % y no 6,62 %.
4. **`clientes` = 95.420**, no 96.096: son las personas con al menos un ítem en el universo. Los 775 pedidos sin ítems no aportan clientes.
5. **Cifras de referencia con fecha:** los valores de este documento corresponden a la publicación del 2026-12-09. Si la estrella se republica, cambian; la aceptación debe comparar contra la medición del momento, no contra el texto.
6. **`generado_en`** se emite en UTC con `Z`; el dataset no tiene zona horaria y no se convierte.
7. **Advertencias:** textos exactos de la sección 4.11; el backend no inventa mensajes nuevos ni los traduce a otro idioma.
8. **Año por rango de fechas**, no por `extract(year …)` en el `WHERE`, para usar `idx_hechos_ventas_fecha_compra`.
9. **`dim_fecha` no se usa.** No añadir la unión.
10. **Sin caché en memoria entre peticiones.** La única caché es la cabecera HTTP de 60 s.
11. **`maxDuration`:** declarar 30 s y verificar el límite real del plan de Vercel; si el plan impone 10 s, bajar el `statement_timeout` a 6 s.
12. **Errores:** los controladores no devuelven `str(exc)`; toda excepción se traduce a un código del catálogo 3.4.
13. **El frontend no calcula porcentajes de negocio** (excepto la distribución de calificaciones, que puede derivar de `pedidos`), ni ticket, ni acumulados: los recibe ya calculados.
