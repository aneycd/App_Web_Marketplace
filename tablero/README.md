# Tablero analítico Olist

Aplicación web hecha con **Flask (MVC)** que responde 7 preguntas de negocio sobre el marketplace brasileño **Olist**. Lee siempre del esquema `estrella` de **Supabase (PostgreSQL)** y está preparada para publicarse sola en **Vercel**.

No contiene agentes de IA ni modelos: solo consultas SQL de lectura, tablas resumen y una caché en memoria de 10 minutos.

---

## 1. Las 7 preguntas de negocio

| # | Pregunta | Bloque del panel |
|---|---|---|
| 1 | ¿Cuánto vendemos y cómo evolucionan las ventas mes a mes? | Ventas por mes y ticket promedio |
| 2 | ¿Qué categorías concentran las ventas? (Pareto) | Top 10 de categorías con porcentaje y acumulado |
| 3 | ¿En qué estados de Brasil están nuestros clientes? | Top 10 de estados por ventas y clientes |
| 4 | ¿Cómo pagan los clientes? | Distribución por tipo de pago |
| 5 | ¿Entregamos a tiempo? | Días promedio de entrega y % de tardanzas por mes |
| 6 | ¿Qué tan satisfechos quedan los clientes y cuánto pesa una entrega tardía? | Distribución de calificaciones 1–5 y promedios a tiempo vs. tardío |
| 7 | ¿Quiénes son los vendedores que más venden? | Top 10 de vendedores con ciudad, estado, ventas y pedidos |

Además muestra indicadores generales (ventas, flete, pedidos, ticket promedio, clientes, calificación promedio y porcentaje de entrega tardía) y dos filtros globales que afectan todos los bloques:

- **Año de la compra:** Todos, 2016, 2017 y 2018.
- **Estado del cliente:** Todos y las 27 unidades federativas presentes en los datos.

### Definiciones de negocio

- **Ventas:** suma de `precio` de `estrella.hechos_ventas`. El **flete** se muestra aparte.
- **Pedidos:** cantidad de `id_pedido` distintos en `hechos_ventas`.
- **Ticket promedio:** ventas divididas entre pedidos.
- **Clientes:** cantidad de `id_cliente_unico` distintos.
- **Año:** año de `fecha_compra` del pedido.
- **Preguntas 4, 5 y 6:** se calculan **por pedido**, no por producto. Primero se obtiene la lista de `id_pedido` distintos con los filtros aplicados y luego se une con `dim_pedido`. Un pedido nunca se cuenta dos veces.
- **Entrega tardía y días de entrega:** se calculan solo sobre pedidos que tienen `dias_entrega` registrado.
- **Moneda:** reales brasileños (R$), con punto para miles y coma para decimales en la interfaz.

---

## 2. Arquitectura

Patrón **MVC** dentro de `tablero/app`:

```text
tablero/
├── api/
│   └── index.py              Punto de entrada serverless de Vercel (expone app = create_app())
├── app/
│   ├── __init__.py           Fábrica de Flask (create_app), manejo de errores 404/405/500
│   ├── config.py             Constantes, carga de DATABASE_URL y .env
│   ├── controllers/          Rutas de Flask (capa controller)
│   │   ├── api.py            GET /api/filtros y GET /api/datos
│   │   ├── salud.py          GET /salud
│   │   └── tablero.py        GET / (página principal)
│   ├── models/               Lógica de negocio y acceso a datos (capa model)
│   │   ├── consultas.py      SQL sobre las tablas resumen + caché de 600 s
│   │   └── db.py             Conexión de solo lectura a Supabase, consultas y redacción de secretos
│   ├── views/
│   │   └── templates/        Plantillas Jinja (index.html, error.html, base.html)
│   └── static/
│       ├── css/estilos.css   Estilos del tablero
│       └── js/               tablero.js (fetch + formato) y graficos.js (Chart.js)
├── iniciar_local.py          Servidor local en http://localhost:5000
├── vercel.json               Configuración de Vercel (builds y routes)
├── requirements.txt          Dependencias mínimas para Vercel
├── .python-version           Versión de Python para Vercel (3.12)
└── README.md                 Este documento
```

**Flujo de una petición:** el navegador pide `/`, la vista entrega el HTML con las opciones iniciales de filtros y luego `tablero.js` consulta `/api/filtros` y `/api/datos`. Los controladores validan parámetros y delegan en `models/consultas.py`, que abre **una conexión de solo lectura por petición**, ejecuta consultas parametrizadas sobre las tablas `resumen_*`, arma el JSON y cierra la conexión. Los estilos y scripts se sirven desde `/static`.

### Tecnologías

- Python 3.12
- Flask
- psycopg2-binary (PostgreSQL / Supabase)
- python-dotenv
- Chart.js (cargado en el navegador desde CDN jsDelivr)
- `uv` para el entorno local y Vercel para el despliegue

---

## 3. Datos: Supabase y esquema `estrella`

El tablero **no usa `olist.duckdb` ni los CSV de `Insumos/` en tiempo de ejecución**. Todo sale de Supabase, esquema `estrella`, con el usuario de la base en sesión de solo lectura.

### Tablas base (6)

`hechos_ventas`, `dim_cliente`, `dim_pedido`, `dim_producto`, `dim_vendedor`, `dim_fecha`.

### Tablas resumen (9)

Las crea y recarga `pipeline/06_resumenes_supabase.py` (fuera de esta carpeta, en la raíz del proyecto). Permiten responder cada bloque sin recorrer `hechos_ventas`:

| Tabla | Contenido |
|---|---|
| `resumen_indicadores` | Indicadores para las 112 combinaciones de filtro (4 opciones de año × 28 de estado, incluyendo "Todos") |
| `resumen_ventas_mes` | Ventas y pedidos por año, mes y estado del cliente |
| `resumen_categorias` | Ventas por año, estado del cliente y categoría |
| `resumen_estados` | Clientes distintos y ventas por estado, con y sin año |
| `resumen_pagos` | Pedidos por año, estado y tipo de pago (universo con ítems) |
| `resumen_pagos_todos` | Pedidos por tipo de pago sobre todos los pedidos con pago (incluye pedidos sin ítems) |
| `resumen_entrega_mes` | Pedidos medidos, suma de días y pedidos tardíos por año, mes y estado |
| `resumen_satisfaccion` | Distribución de calificaciones y promedios por combinación de filtros |
| `resumen_vendedores` | Ventas y pedidos distintos por año, estado y vendedor |

`/salud` informa `"tablas": 15` (6 base + 9 resumen). Si las tablas resumen no existen o están vacías, `/api/datos` responde 500.

---

## 4. Ejecución local

### Requisitos

- Python 3.12 o superior
- [`uv`](https://docs.astral.sh/uv/) instalado (no se usa `pip`)
- Un archivo `.env` en la raíz del proyecto (o en `tablero/`) con la cadena de conexión de Supabase

### Configurar `DATABASE_URL`

Crea `.env` en la raíz del repositorio:

```dotenv
DATABASE_URL=postgresql://USUARIO:CONTRASENA@HOST:PUERTO/BASE?sslmode=require
```

- Reemplaza el valor por la cadena real de tu proyecto de Supabase.
- La aplicación agrega `sslmode=require` en memoria si la cadena no lo trae.
- `.env` ya está en `.gitignore`: **nunca** debe subirse al repositorio ni pegarse en informes, logs o capturas.
- Si usas la conexión directa de Supabase y tu red solo soporta IPv4, utiliza la cadena del **pooler** de Supabase.

### Iniciar el tablero

Desde la raíz del proyecto:

```powershell
uv run python tablero/iniciar_local.py
```

O ejecuta `iniciar_tablero.bat`, que inicia el servidor y abre el navegador.

Luego abre **http://localhost:5000**. Para detenerlo, cierra la ventana o pulsa `Ctrl+C`. Para desarrollo con recarga automática: `TABLERO_DEBUG=1 uv run python tablero/iniciar_local.py`.

---

## 5. Rutas y contrato JSON

| Método | Ruta | Descripción | Cabecera `Cache-Control` |
|---|---|---|---|
| `GET` | `/` | Página principal del tablero (HTML) | — |
| `GET` | `/static/...` | CSS y JavaScript | — |
| `GET` | `/api/filtros` | Años y estados disponibles para los selectores | `public, max-age=60, stale-while-revalidate=300` |
| `GET` | `/api/datos?anio=...&estado=...` | Panel completo con indicadores, series y listas | `public, max-age=60, stale-while-revalidate=300` |
| `GET` | `/salud` | Comprobación de conexión sin datos sensibles | `no-store` |

- `anio`: `Todos`, `2016`, `2017` o `2018` (si se omite, `Todos`).
- `estado`: `Todos` o una UF de dos letras (si se omite, `Todos`).
- El formato completo del contrato está en `reportes/arquitectura_tablero.md`.

### Ejemplo de `GET /api/filtros`

```json
{
  "anios": [
    { "valor": "Todos", "etiqueta": "Todos" },
    { "valor": "2016", "etiqueta": "2016" },
    { "valor": "2017", "etiqueta": "2017" },
    { "valor": "2018", "etiqueta": "2018" }
  ],
  "estados": [
    { "valor": "Todos", "etiqueta": "Todos" },
    { "valor": "AC", "etiqueta": "AC" },
    { "valor": "...", "etiqueta": "..." }
  ],
  "meta": {
    "generado_en": "2026-12-16T19:20:00Z",
    "moneda": "BRL",
    "anios": 3,
    "estados": 27,
    "advertencias": []
  }
}
```

### Ejemplo de `GET /api/datos`

```json
{
  "meta": {
    "anio": "Todos",
    "estado": "Todos",
    "generado_en": "2026-12-16T19:20:00Z",
    "moneda": "BRL",
    "truncado": { "categorias": true, "estados": true, "pagos": false, "vendedores": true },
    "totales": {
      "categorias_distintas": 74,
      "estados_distintos": 27,
      "tipos_pago_distintos": 5,
      "meses_con_ventas": 24
    },
    "advertencias": ["..."]
  },
  "indicadores": {
    "ventas": 13591643.7,
    "flete": 2256599.44,
    "pedidos": 98666,
    "ticket_promedio": 137.75,
    "clientes": 95420,
    "calificacion_promedio": 4.1,
    "porcentaje_entrega_tardia": 6.77
  },
  "ventas_por_mes": [
    { "anio": 2016, "mes": 9, "etiqueta": "2016-09", "ventas": 267.36, "pedidos": 3, "ticket_promedio": 89.12 }
  ],
  "categorias": [
    { "categoria": "health_beauty", "ventas": 1258681.34, "porcentaje": 9.26, "porcentaje_acumulado": 9.26 }
  ],
  "estados": [
    { "estado": "SP", "clientes": 39981, "ventas": 5202955.05, "porcentaje": 38.28 }
  ],
  "pagos": [
    { "tipo_pago": "credit_card", "pedidos": 74975, "porcentaje": 75.4 }
  ],
  "entrega_por_mes": [
    { "anio": 2016, "mes": 9, "etiqueta": "2016-09", "dias_promedio": 55.0, "porcentaje_tardio": 100.0, "pedidos_medidos": 1 }
  ],
  "satisfaccion": {
    "distribucion": [
      { "calificacion": 1, "pedidos": 10824 },
      { "calificacion": 2, "pedidos": 3069 },
      { "calificacion": 3, "pedidos": 8080 },
      { "calificacion": 4, "pedidos": 19006 },
      { "calificacion": 5, "pedidos": 56938 }
    ],
    "promedio": 4.1,
    "promedio_a_tiempo": 4.23,
    "promedio_tardio": 2.27,
    "pedidos_con_calificacion": 97917
  },
  "vendedores": [
    { "id_vendedor": "4869f7a5...", "ciudad": "guariba", "estado": "SP", "ventas": 229472.63, "pedidos": 1132 }
  ]
}
```

### Ejemplo de `GET /salud`

```json
{
  "ok": true,
  "base_datos": "disponible",
  "esquema": "estrella",
  "tablas": 15,
  "latencia_ms": 918,
  "generado_en": "2026-12-16T19:20:00Z"
}
```

### Errores

Formato uniforme:

```json
{
  "error": {
    "codigo": "parametro_invalido",
    "mensaje": "El año indicado no está disponible.",
    "detalle": { "parametro": "anio", "valor_recibido": "1999", "valores_permitidos": ["Todos", "2016", "2017", "2018"] }
  }
}
```

| HTTP | `codigo` | Cuándo |
|---|---|---|
| 400 | `parametro_invalido` | Año o estado fuera de la lista real |
| 404 | `no_encontrado` | Ruta inexistente (HTML en páginas, JSON en `/api/*` y `/salud`) |
| 405 | `metodo_no_permitido` | Método HTTP no permitido |
| 500 | `consulta_fallida` | La conexión funciona pero una consulta falla (por ejemplo, faltan tablas resumen) |
| 500 | `interno` | Error inesperado |
| 503 | `configuracion_incompleta` | Falta `DATABASE_URL` o tiene el marcador de ejemplo |
| 503 | `base_datos_no_disponible` | No se pudo conectar con Supabase |

---

## 6. Rendimiento y caché

- **Consultas sobre tablas resumen:** las 10 consultas del tablero (2 de filtros + 8 de negocio) leen las tablas `resumen_*` con índices; ninguna recorre `hechos_ventas` en una petición normal.
- **Caché en memoria de 600 s (10 minutos) por proceso:** guarda la lista de filtros y el panel completo por combinación normalizada de `(año, estado)`. Si el panel está en caché, no se abre conexión a Supabase. Se devuelven copias para no alterar la caché y los errores no se cachean.
- **Una conexión por petición:** solo lectura, `sslmode=require`, consultas parametrizadas y cierre garantizado.
- **Medición local** (carga completa `/` + `/api/filtros` + `/api/datos`, mediana):

| Prueba | Antes de tablas resumen y caché | Primera visita (va a Supabase) | Segunda visita (caché) |
|---|---:|---:|---:|
| Sin filtros | 8.141 ms | 1.538 ms | 30 ms |
| 2018 + SP | 5.266 ms | 1.479 ms | 29 ms |

El detalle de la medición, la metodología y la verificación de exactitud están en `reportes/velocidad_tablero.md`.

**En Vercel:** cada instancia de función tiene su propia caché en memoria, que se pierde cuando la instancia se recicla. Las instancias nuevas consultan Supabase (primera visita ~1,5–2 s). Además, las respuestas HTTP llevan `Cache-Control: public, max-age=60, stale-while-revalidate=300`. Un cambio en Supabase puede tardar hasta 10 minutos en verse con la instancia encendida.

---

## 7. Despliegue en Vercel

La carpeta `tablero/` es autónoma: contiene la aplicación, el punto de entrada serverless, `requirements.txt`, `.python-version` y `vercel.json`. El resto del repositorio (pipeline, reportes, `Insumos/`, `olist.duckdb`) no se sube a la función.

### Antes de desplegar

1. Verifica que el esquema `estrella` en Supabase tenga las 6 tablas base y las 9 tablas `resumen_*` cargadas.
2. Sube el proyecto a GitHub (u otro proveedor soportado por Vercel). Comprueba que `.env`, `olist.duckdb` e `Insumos/` **no** estén en el repositorio (ya están en `.gitignore`).
3. Ten a mano la cadena de conexión de Supabase para el paso de variables de entorno.

### Configuración del proyecto en Vercel

Al importar el repositorio en **Vercel → Add New → Project**, configura exactamente:

| Campo en Vercel | Valor |
|---|---|
| **Repository** | Tu repositorio de GitHub |
| **Project Name** | El que prefieras (por ejemplo, `olist-tablero`) |
| **Root Directory** | `tablero` (obligatorio) |
| **Framework Preset** | `Other` (otro) |
| **Build Command** | Déjalo vacío / desactivado |
| **Output Directory** | Déjalo vacío / desactivado |
| **Install Command** | `pip install -r requirements.txt` (o déjalo por defecto si Vercel instala solo el archivo) |
| **Environment Variables** | `DATABASE_URL` (ver abajo) |
| **Function Region** (opcional, en Settings → Functions) | La región más cercana a tu proyecto de Supabase (por ejemplo, Washington D.C. `iad1` si Supabase está en `us-east-1`) |

> **Importante sobre el Framework Preset:** elige **Other**. La app usa la función Python de `api/index.py` declarada en `vercel.json` con `builds` (`@vercel/python`) y `routes`; no necesita el preset de Flask.

### Variable de entorno

En **Environment Variables** (sección de configuración del proyecto o Settings → Environment Variables) agrega:

| Key | Value | Environments |
|---|---|---|
| `DATABASE_URL` | Cadena PostgreSQL de Supabase (con `sslmode=require`) | Production, Preview y Development (o al menos Production) |

- Marca la variable como **Sensitive** si la interfaz lo permite.
- No la escribas en el repositorio, en el README ni en capturas.
- Si cambias o agregas la variable después de desplegar, haz **Redeploy** para que la función la tome.

### Desplegar

Pulsa **Deploy**. Vercel instalará las versiones fijadas en `tablero/requirements.txt` (`flask==3.1.0`, `psycopg2-binary==2.9.10`, `python-dotenv==1.0.1`), compilará `api/index.py` con `@vercel/python` (`maxLambdaSize: 15mb`) y aplicará la ruta de `tablero/vercel.json` (`/(.*)` → `api/index.py`). La versión de Python (`3.12`) se fija con `tablero/.python-version`.

### Verificación después del deploy

Sustituye `https://TU-PROYECTO.vercel.app` por tu URL real:

1. `https://TU-PROYECTO.vercel.app/salud` → debe devolver `200` con `"ok": true`, `"base_datos": "disponible"`, `"tablas": 15` y sin cadenas de conexión.
2. `https://TU-PROYECTO.vercel.app/` → debe mostrar el tablero con indicadores y 7 bloques.
3. `https://TU-PROYECTO.vercel.app/api/filtros` → debe listar años `2016`, `2017`, `2018` (más `Todos`) y 27 estados.
4. `https://TU-PROYECTO.vercel.app/api/datos` → sin filtros debe dar Ventas `13591643.7`, Pedidos `98666`, Ticket `137.75`.
5. `https://TU-PROYECTO.vercel.app/api/datos?anio=2018` → Ventas `7386050.8`.
6. `https://TU-PROYECTO.vercel.app/api/datos?anio=1999` → `400` con `parametro_invalido`.

### Archivos que intervienen en el despliegue

- **`tablero/vercel.json`**: `builds` con `@vercel/python` para `api/index.py` (`maxLambdaSize: 15mb`) y `routes` que envían `/(.*)` a `api/index.py`.
- **`tablero/api/index.py`**: punto de entrada que expone `app = create_app()`.
- **`tablero/requirements.txt`**: solo `flask==3.1.0`, `psycopg2-binary==2.9.10` y `python-dotenv==1.0.1` (nada de `duckdb`, `pandas` ni dependencias del pipeline).
- **`tablero/.python-version`**: fija Python `3.12`.

---

## 8. Seguridad

- **Solo lectura:** la sesión de PostgreSQL se abre con `default_transaction_read_only=on`; todas las consultas son `SELECT`/`WITH` parametrizadas con `%(nombre)s`. Nunca se construye SQL concatenando valores del usuario.
- **Sin secretos en respuestas ni logs:** `db.py` redacta la cadena, el usuario, la contraseña y el host en cualquier error antes de registrarlo. `/salud` solo devuelve estado, conteo de tablas y latencia.
- **Archivos excluidos:** `.env`, `.venv/`, `olist.duckdb`, `Insumos/` y `__pycache__/` están en `.gitignore`.
- **Recomendaciones:** usa un rol de base de datos de solo lectura para el tablero, no publiques el archivo `.env`, rota la contraseña si se filtra y no pegues la cadena de conexión en el chat, informes o issues.

---

## 9. Mantenimiento

- **Si se republica el esquema `estrella`:** vuelve a ejecutar el pipeline en la raíz del proyecto (con `uv run`, nunca `pip`). Las tablas resumen se recalculan con:

  ```powershell
  uv run python pipeline/06_resumenes_supabase.py
  ```

  El script es re-ejecutable y actualiza las 9 tablas `resumen_*` en una sola transacción.
- **Caché local:** si necesitas ver datos nuevos de inmediato, reinicia la app local (la caché se vacía). En Vercel, espera a que expire la caché de la instancia (máximo 10 minutos) o haz Redeploy.
- **Cambios en la lista de años o estados:** se reflejan automáticamente al leerse de las tablas resumen; si cambia el esquema, actualiza `pipeline/06_resumenes_supabase.py`.
- **Dependencias locales:** se instalan solo con `uv add`; para Vercel, `tablero/requirements.txt` debe contener únicamente las librerías que el tablero usa en tiempo de ejecución.

---

## 10. Solución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| `/salud` devuelve `503` con `configuracion_incompleta` | Falta `DATABASE_URL` o tiene el marcador de ejemplo | Configura la variable en Vercel (o `.env` en local) y haz Redeploy |
| `/salud` devuelve `503` con `base_datos_no_disponible` | Cadena incorrecta, contraseña sin codificar, proyecto Supabase pausado o conexión IPv6 no disponible | Usa la cadena del pooler de Supabase, codifica caracteres especiales de la contraseña y reactiva el proyecto si está pausado |
| `/api/datos` devuelve `500` con `consulta_fallida` | Faltan las tablas `resumen_*` o están desactualizadas | Ejecuta `uv run python pipeline/06_resumenes_supabase.py` y revisa los logs de la función |
| `/api/datos` devuelve `400` con `parametro_invalido` | Año o estado no permitido | Usa `Todos`, `2016`, `2017`, `2018` y una UF válida (27 estados) |
| En Vercel la página da `404` | Root Directory incorrecto o Framework Preset distinto de `Other` | Configura Root Directory = `tablero`, Framework Preset = `Other` y vuelve a desplegar con el `vercel.json` actualizado |
| En Vercel falla el import de `app` | Se subió la carpeta raíz completa o faltó `tablero/api/index.py` | Verifica que Root Directory sea `tablero` y que el archivo exista |
| La función excede el tiempo máximo | Cold start de Supabase o región lejana | Elige la región de función más cercana a Supabase; la primera carga medida es ~1,5–2 s y el límite es 30 s |
| Los datos no cambian tras actualizar Supabase | Caché en memoria de 10 minutos o caché HTTP de 60 s | Espera a que expire o reinicia/redeploy la app |
| Los gráficos no aparecen | Chart.js se carga desde CDN y el navegador no tiene acceso | Permite `cdn.jsdelivr.net` o descarga Chart.js y sírvelo localmente |
| `/salud` informa más de 6 tablas | Es el conteo esperado: incluye las 9 tablas resumen | No es un error; son 15 en total |

---

## 11. Documentación relacionada

- `reportes/arquitectura_tablero.md`: contrato detallado de rutas, JSON, UI y reglas.
- `reportes/velocidad_tablero.md`: medición antes/después, tablas resumen y verificación de cifras.
- `reportes/publicacion_supabase.md`: publicación del esquema `estrella` en Supabase.
- `pipeline/06_resumenes_supabase.py`: creación y recarga de las tablas resumen.
- `AGENTS.md`: reglas del proyecto (idioma, datos inmutables, `uv`, secretos).

---

**Proyecto académico:** Universidad Fundepos · Técnico en IA Empresarial · Módulo 4.
