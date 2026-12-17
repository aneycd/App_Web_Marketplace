# Arquitectura de la aplicación — operador del pipeline Olist

**Proyecto:** pipeline de datos Olist
**Documento:** contrato de arquitectura MVC para la aplicación Flask local
**Fecha:** 2026-12-02
**Autor:** arquitecto (Entrega 5 de 7)
**Estado:** vigente. Es el contrato obligatorio para `backend` y `frontend`, que trabajan en paralelo.

---

## 1. Objetivo y alcance

### 1.1. Qué es

Una aplicación web **local** en Python con Flask y arquitectura MVC que permite operar el pipeline de datos Olist con botones, sin usar la terminal. Su única función es:

1. Ejecutar, uno por uno, los cuatro scripts de `pipeline/` (`01_perfilar.py`, `02_limpiar.py`, `03_validar.py`, `04_modelar.py`) como procesos aparte.
2. Ejecutar los cuatro en orden con un solo botón, deteniéndose en la primera falla.
3. Mostrar, por etapa, el estado (sin ejecutar / correcto / con error), la hora de la última ejecución y su duración.
4. Mostrar el estado de la base `olist.duckdb`: filas de cada tabla de los esquemas `crudo`, `limpio` y `estrella`, más dos cifras grandes (filas de `estrella.hechos_ventas` y suma de `estrella.hechos_ventas.precio`).
5. Mostrar los tres informes de `reportes/` en tres pestañas: `inventario.md`, `bitacora.md` y `reporte_validacion.md`.
6. Bloquear el botón "4. Modelar" mientras la validación no lo permita.

### 1.2. Qué NO hace (límites explícitos)

| No hace | Motivo |
|---|---|
| No contiene agentes de IA, modelos, prompts ni llamadas a servicios externos. | Regla de `AGENTS.md`. La app solo orquesta scripts. |
| No escribe, corrige ni transforma datos de `Insumos/`, `crudo`, `limpio` o `estrella`. | Los datos solo los escriben los scripts del pipeline. |
| No reemplaza ni reimplementa la lógica del pipeline. | La app no sabe limpiar, validar ni modelar: solo invoca los scripts. |
| No modifica scripts de `pipeline/` ni informes de `reportes/`. | Son insumos de solo lectura para la app (los scripts escriben sus informes). |
| No construye tableros analíticos, gráficos de negocio ni consultas ad-hoc. | Fuera de alcance del plan de trabajo. |
| No usa `pip`, ni crea un entorno virtual propio, ni instala dependencias en tiempo de ejecución. | Regla del proyecto: solo `uv add` / `uv run`. |
| No expone la app fuera de la máquina local. | Escucha en `127.0.0.1:5000`. |

### 1.3. Supuestos de partida (verificados)

- `olist.duckdb` existe con 3 esquemas: `crudo` (8 tablas, 550.759 filas), `limpio` (8 tablas, 545.762 filas), `estrella` (6 tablas, 348.352 filas).
- Existen los 4 scripts en `pipeline/` y los 3 informes en `reportes/`.
- `pyproject.toml` declara `duckdb` y `pandas`; **Flask todavía no está instalado** (lo instala el backend con `uv add`).
- Python 3.12 gestionado por `uv`; el proyecto se ejecuta siempre desde su raíz.

---

## 2. Árbol de carpetas y archivos de `app/`

Estado actual: **carpetas creadas y vacías** (con `.gitkeep`). Los archivos listados con responsabilidad son los que **deben crear** `backend` y `frontend`; este documento no contiene su contenido.

```text
app/
├── __init__.py                       # [backend]  fábrica create_app()
├── main.py                           # [backend]  arranque del servidor
├── config.py                         # [backend]  rutas y constantes
├── models/
│   ├── __init__.py                   # [backend]
│   ├── etapas.py                     # [backend]  catálogo de las 4 etapas
│   ├── ejecutor.py                   # [backend]  subprocess + uv run
│   ├── estado_ejecucion.py           # [backend]  persistencia del estado
│   ├── pipeline.py                   # [backend]  orquestación y bloqueo
│   ├── base_datos.py                 # [backend]  DuckDB solo lectura
│   ├── informes.py                   # [backend]  lectura de los 3 .md
│   └── validacion.py                 # [backend]  habilitación de Modelar
├── controllers/
│   ├── __init__.py                   # [backend]
│   ├── principal.py                  # [backend]  GET /
│   ├── ejecucion.py                  # [backend]  POST ejecutar + GET estado
│   ├── base_datos.py                 # [backend]  GET /api/base-datos
│   └── informes.py                   # [backend]  GET informes (JSON y HTML)
├── views/
│   └── templates/
│       ├── base.html                 # [frontend] layout común
│       ├── index.html                # [frontend] pantalla principal
│       ├── informe.html              # [frontend] informe a página completa
│       ├── error.html                # [frontend] página de error
│       └── partials/
│           ├── botones_etapas.html   # [frontend] 4 botones + estado
│           ├── estado_etapa.html     # [frontend] macro de una etapa
│           ├── panel_base_datos.html # [frontend] panel de la base
│           └── pestanas_informes.html# [frontend] las 3 pestañas
├── static/
│   ├── css/
│   │   └── estilos.css               # [frontend] estilos
│   └── js/
│       └── app.js                    # [frontend] polling y pestañas
└── estado/                           # [runtime] generado por la app
    ├── estado_ejecucion.json         # [backend]  estado persistido
    └── logs/
        ├── 01_perfilar.log         # [backend]  salida de cada etapa
        ├── 02_limpiar.log
        ├── 03_validar.log
        └── 04_modelar.log
```

**Total: 26 archivos previstos** — 3 `__init__.py`, 7 modelos, 4 controladores, 8 plantillas, 2 archivos estáticos, más `main.py` y `config.py` — además de los 4 logs y el JSON de estado, que son de ejecución y no se versionan.

### 2.1. Responsabilidad por archivo

| Archivo | Responsable | Responsabilidad (una línea) |
|---|---|---|
| `app/__init__.py` | backend | `create_app()`: crea la app, registra blueprints, filtros Jinja (`fecha`, `moneda`, `duracion`), manejadores de error y la carpeta estática. |
| `app/main.py` | backend | Punto de entrada: `create_app().run(host="127.0.0.1", port=5000, debug=False)`. |
| `app/config.py` | backend | Rutas absolutas del proyecto, nombres de etapas e informes, timeout por etapa, intervalo de polling. Única fuente de rutas. |
| `app/models/__init__.py` | backend | Paquete de modelos; sin lógica. |
| `app/models/etapas.py` | backend | Catálogo estático e inmutable de las 4 etapas (id, número, nombre visible, script, informe que produce). |
| `app/models/ejecutor.py` | backend | Lanza un script como proceso aparte con `uv run python`, captura `stdout`/`stderr`, mide duración, aplica timeout y devuelve el resultado. No decide nada más. |
| `app/models/estado_ejecucion.py` | backend | Lee y escribe `app/estado/estado_ejecucion.json` con escritura atómica; estado inicial `sin_ejecutar`; recorta logs. |
| `app/models/pipeline.py` | backend | Orquesta la ejecución de una etapa y del pipeline completo en un hilo; garantiza una sola ejecución a la vez; corta en la primera falla; respeta el bloqueo de Modelar. |
| `app/models/base_datos.py` | backend | Abre `olist.duckdb` en solo lectura, cuenta filas de las 22 tablas y calcula las dos cifras grandes, cerrando la conexión siempre. |
| `app/models/informes.py` | backend | Localiza, lee y convierte a HTML los 3 informes; devuelve metadatos (existencia, tamaño, fecha de modificación). |
| `app/models/validacion.py` | backend | Implementa la regla de habilitación del botón Modelar y devuelve el motivo del bloqueo. |
| `app/controllers/__init__.py` | backend | Paquete de controladores; sin lógica. |
| `app/controllers/principal.py` | backend | Blueprint `/`: construye el contexto de la pantalla principal y renderiza `index.html`. |
| `app/controllers/ejecucion.py` | backend | Endpoints de ejecución y de consulta de estado; valida etapa, bloqueo y concurrencia; traduce a códigos HTTP. |
| `app/controllers/base_datos.py` | backend | Endpoint JSON del estado de la base; captura el error de base ocupada y responde `disponible: false`. |
| `app/controllers/informes.py` | backend | Endpoints de informes: JSON para las pestañas y HTML para abrir un informe completo. |
| `app/views/templates/base.html` | frontend | Esqueleto HTML, cabecera, carga de `estilos.css` y `app.js`, bloque de contenido. |
| `app/views/templates/index.html` | frontend | Pantalla principal: botones, estados, panel de base y pestañas. Solo consume el contexto del contrato. |
| `app/views/templates/informe.html` | frontend | Página independiente con un informe renderizado y enlaces a los otros dos. |
| `app/views/templates/error.html` | frontend | Página de error 404/500 con código y mensaje. |
| `app/views/templates/partials/botones_etapas.html` | frontend | Los 4 botones en orden, el botón de pipeline completo y la zona de estado por etapa. |
| `app/views/templates/partials/estado_etapa.html` | frontend | Macro/partial reutilizable que pinta estado, hora y duración de una etapa. |
| `app/views/templates/partials/panel_base_datos.html` | frontend | Panel "Estado de la base de datos" con las 3 tablas de conteos y las 2 cifras grandes. |
| `app/views/templates/partials/pestanas_informes.html` | frontend | Las 3 pestañas y sus contenedores de contenido. |
| `app/static/css/estilos.css` | frontend | Estilos: tres estados con color y texto, botón bloqueado, tablas, pestañas, legibilidad en portátil. |
| `app/static/js/app.js` | frontend | Envía los POST, hace polling de `/api/estado`, actualiza estados/panel y cambia de pestaña. Sin lógica de negocio. |

---

## 3. Separación MVC

### 3.1. `models/` — lógica y acceso a datos

Todo lo que sabe **cómo** se hace:

- Construir y lanzar el comando de cada script (`ejecutor.py`), con `subprocess`, `cwd` en la raíz, timeout y captura de salida.
- Persistir y leer el estado de ejecución (`estado_ejecucion.py`) y decidir el estado inicial.
- Orquestar orden, corte y exclusión mutua (`pipeline.py`).
- Consultar DuckDB en solo lectura y cerrar (`base_datos.py`).
- Leer y convertir informes (`informes.py`).
- Aplicar la regla de habilitación (`validacion.py`).

Los modelos **no** conocen Flask: no importan `request`, `jsonify` ni `render_template`, y no devuelven códigos HTTP. Reciben y devuelven diccionarios/listas simples (los contratos de la sección 4).

### 3.2. `controllers/` — rutas y traducción HTTP

Todo lo que sabe **cuándo** se hace y **cómo se responde**:

- Declarar los blueprints y exactamente las rutas de la sección 5, sin agregar ni renombrar.
- Validar la entrada: `etapa_id` e `informe_id` contra listas blancas.
- Traducir el estado del modelo a códigos HTTP (200, 202, 400, 404, 409, 423) y al sobre JSON.
- Decidir qué plantilla se renderiza y con qué variables (sección 4).
- Manejar errores 404/500: JSON para rutas `/api/*`, HTML para el resto.

Los controladores **no** ejecutan `subprocess`, **no** abren DuckDB y **no** leen archivos directamente: siempre a través de `models/`.

### 3.3. `views/templates/` — presentación

- HTML Jinja que solo recorre e imprime las variables entregadas.
- Prohibido: consultas a la base, cálculo de duraciones o fechas, lectura de archivos, reglas de negocio, `subprocess`.
- Todo texto formateado (hora legible, duración legible, moneda) llega ya formateado desde el backend; la plantilla solo lo muestra.
- Las actualizaciones dinámicas usan `data-*` estables (sección 4.8) y `app.js`.

### 3.4. `static/` — estilos y comportamiento de cliente

- `css/estilos.css`: presentación visual, incluida la distinción de los tres estados con **color + texto + icono**.
- `js/app.js`: dispara los POST, hace polling cada 2 s mientras hay ejecución, actualiza el DOM y gestiona pestañas. No calcula estados ni decide habilitaciones: solo pinta lo que recibe.

---

## 4. Contrato de datos backend → vista

### 4.0. Convenciones generales

- Fechas y horas: ISO 8601 **local, sin zona horaria** (`"2026-12-02T20:36:31"`). Se acompaña siempre una versión legible `dd/mm/aaaa hh:mm:ss`.
- Duraciones: número de segundos con 2 decimales (`float`) más texto legible con coma decimal (`"12,4 s"`).
- Importes: número (`float`/`Decimal` serializado como número) más texto formateado con separador de miles y coma decimal (`"13.591.643,70"`). Moneda: BRL.
- Identificadores de etapa: `"perfilar" | "limpiar" | "validar" | "modelar"`.
- Identificadores de informe: `"inventario" | "bitacora" | "validacion"`.
- Estados: `"sin_ejecutar" | "correcto" | "con_error"`. Textos visibles: `"Sin ejecutar" | "Correcto" | "Con error"`.
- Los `null` son válidos y significan "no aplica / no disponible"; la vista debe mostrarlos como `"—"`.

### 4.1. `Etapa` (definición estática)

```python
{
  "id": "limpiar",                                  # str
  "numero": 2,                                      # int 1..4
  "nombre": "2. Limpiar",                           # str, texto del botón
  "script": "pipeline/02_limpiar.py",               # str, ruta relativa a la raíz
  "informe": "bitacora"                             # str | None, informe que produce
}
```

Catálogo exacto y ordenado:

| id | numero | nombre | script | informe |
|---|---:|---|---|---|
| `perfilar` | 1 | `1. Perfilar` | `pipeline/01_perfilar.py` | `inventario` |
| `limpiar` | 2 | `2. Limpiar` | `pipeline/02_limpiar.py` | `bitacora` |
| `validar` | 3 | `3. Validar` | `pipeline/03_validar.py` | `validacion` |
| `modelar` | 4 | `4. Modelar` | `pipeline/04_modelar.py` | `bitacora` |

### 4.2. `EstadoEtapa`

```python
{
  "id": "limpiar",                                  # str
  "estado": "correcto",                             # "sin_ejecutar"|"correcto"|"con_error"
  "estado_texto": "Correcto",                       # str, para mostrar
  "hora": "2026-12-02T20:36:31",                    # str ISO | None
  "hora_texto": "02/12/2026 20:36:31",              # str | None
  "duracion_seg": 12.43,                            # float | None
  "duracion_texto": "12,4 s",                       # str | None
  "codigo_salida": 0,                               # int | None (None si timeout o no ejecutada)
  "mensaje": None,                                  # str | None, causa corta del error
  "log_archivo": "app/estado/logs/02_limpiar.log"   # str | None
}
```

Reglas de llenado:

- `sin_ejecutar`: `hora`, `duracion_seg`, `codigo_salida`, `log_archivo` y `mensaje` en `null`.
- `correcto`: `codigo_salida = 0`; `mensaje = null`.
- `con_error`: `codigo_salida` distinto de 0, o `null` si hubo timeout; `mensaje` con la última línea útil de `stderr` (máx. 300 caracteres) o `"Tiempo de espera agotado tras N s"`.

### 4.3. `EnCurso`

```python
{
  "activo": False,                                  # bool
  "tipo": None,                                     # "etapa"|"pipeline"|None
  "etapa_actual": None,                             # str | None
  "etapas_pendientes": [],                          # list[str]
  "iniciado_en": None,                              # str ISO | None
  "transcurrido_seg": None                          # float | None
}
```

Cuando `activo` es `true`, `tipo` y `etapa_actual` nunca son `null`.

### 4.4. `Habilitacion`

```python
{
  "puede_modelar": True,                            # bool
  "motivo": None,                                   # str | None, visible en pantalla
  "veredicto": "aprobado",                          # "aprobado"|"fallido"|"sin_informe"
  "archivo_existe": True,                           # bool
  "reglas_fallidas": 0                              # int
}
```

Textos de `motivo` (contrato literal):

- `sin_informe`: `"El informe de validación no existe o está vacío. Ejecuta la etapa 3. Validar."`
- `fallido`: `"El informe de validación contiene N regla(s) FALLIDA. Corrige el pipeline antes de modelar."`

### 4.5. `EstadoBase`

```python
{
  "disponible": True,                               # bool
  "error": None,                                    # str | None
  "generado_en": "2026-12-02T20:41:03",             # str ISO
  "esquemas": {
    "crudo": {
      "existe": True,
      "tablas": [{"nombre": "pedidos", "filas": 99441}],   # list[dict], orden alfabético
      "total_filas": 550759                                # int
    },
    "limpio":   {"existe": True, "tablas": [...], "total_filas": 545762},
    "estrella": {"existe": True, "tablas": [...], "total_filas": 348352}
  },
  "cifras": {
    "filas_hechos_ventas": 112650,                  # int | None
    "suma_precio": 13591643.70,                     # float | None
    "suma_precio_texto": "13.591.643,70",           # str | None
    "moneda": "BRL"                                 # str
  }
}
```

Si la base no se puede abrir (`disponible: false`): `error` con el mensaje, cada esquema con `existe: false`, `tablas: []`, `total_filas: null`, y `cifras` con todos sus valores en `null` salvo `moneda`.

Tablas que se deben listar, siempre en este conjunto y orden alfabético (lista blanca, no `information_schema`):

| Esquema | Tablas |
|---|---|
| `crudo` | `clientes`, `items`, `pagos`, `pedidos`, `productos`, `resenas`, `traduccion`, `vendedores` |
| `limpio` | `clientes`, `items`, `pagos`, `pedidos`, `productos`, `resenas`, `traduccion`, `vendedores` |
| `estrella` | `dim_cliente`, `dim_fecha`, `dim_pedido`, `dim_producto`, `dim_vendedor`, `hechos_ventas` |

### 4.6. `Informe`

```python
{
  "id": "validacion",                               # str
  "titulo": "Reporte de validación",                # str
  "archivo": "reportes/reporte_validacion.md",      # str relativa a la raíz
  "existe": True,                                   # bool
  "contenido_md": "# Reporte...",                   # str | None
  "contenido_html": "<h1>Reporte...</h1>",          # str | None, ya escapado/sanitizado
  "modificado": "2026-12-02T20:36:31",              # str ISO | None
  "tamano_bytes": 8762,                             # int | None
  "error": None                                     # str | None
}
```

Títulos y archivos exactos:

| id | titulo | archivo |
|---|---|---|
| `inventario` | `Inventario` | `reportes/inventario.md` |
| `bitacora` | `Bitácora` | `reportes/bitacora.md` |
| `validacion` | `Reporte de validación` | `reportes/reporte_validacion.md` |

Si el archivo no existe: `existe: false`, contenidos y metadatos en `null`, `error: null`. Si existe pero no se puede leer: `existe: true`, contenidos en `null`, `error` con el mensaje.

### 4.7. `UltimaEjecucion`

```python
{
  "tipo": "pipeline",                               # "etapa"|"pipeline"|None
  "iniciada_en": "2026-12-02T20:40:00",             # str ISO | None
  "terminada_en": "2026-12-02T20:41:12",            # str ISO | None
  "resultado": "correcto",                          # "correcto"|"con_error"|"bloqueado"|"interrumpido"|None
  "etapa_fallida": None                             # str | None
}
```

`bloqueado` se usa cuando el pipeline se detiene porque Modelar no está habilitado; `interrumpido`, si el proceso desaparece sin código de salida.

### 4.8. Variables de plantilla

#### `GET /` → `index.html`

| Variable | Tipo | Contenido |
|---|---|---|
| `etapas` | `list[Etapa]` | Las 4 etapas en orden 1→4. |
| `estados` | `dict[str, EstadoEtapa]` | Clave = id de etapa; las 4 claves siempre presentes. |
| `en_curso` | `EnCurso` | Estado de ejecución actual. |
| `habilitacion` | `Habilitacion` | Permiso de Modelar y motivo. |
| `estado_base` | `EstadoBase` | Panel de la base ya calculado. |
| `resumen_informes` | `list[dict]` | `{"id", "titulo", "existe", "modificado", "url"}` para las 3 pestañas, sin contenido. |
| `ultima_ejecucion` | `UltimaEjecucion` | Resumen de la última corrida. |
| `urls` | `dict[str, str]` | `ejecutar_etapa` (`/api/etapas/{etapa}/ejecutar`), `pipeline` (`/api/pipeline/ejecutar`), `estado` (`/api/estado`), `base_datos` (`/api/base-datos`), `informe` (`/api/informes/{informe}`). |
| `config_ui` | `dict` | `{"intervalo_polling_ms": 2000, "timeout_etapa_seg": 600}`. |

#### `GET /informes/<informe_id>` → `informe.html`

| Variable | Tipo | Contenido |
|---|---|---|
| `informe` | `Informe` | Informe completo ya convertido. |
| `resumen_informes` | `list[dict]` | Igual que en la portada, para navegar entre pestañas. |
| `habilitacion` | `Habilitacion` | Estado del permiso de Modelar. |

#### `GET` de error → `error.html`

| Variable | Tipo | Contenido |
|---|---|---|
| `codigo` | `int` | 404 o 500. |
| `mensaje` | `str` | Texto en español para el usuario. |

### 4.9. Sobre JSON de las rutas `/api/*`

Todas las respuestas usan el mismo sobre:

```python
{
  "ok": True,                                       # bool
  "datos": { ... },                                 # dict | None
  "error": None,                                    # None | {"codigo": "ETAPA_EN_CURSO", "mensaje": "..."}
  "generado_en": "2026-12-02T20:41:03"              # str ISO
}
```

Códigos de error de aplicación (campo `error.codigo`):

| Código | HTTP | Cuándo |
|---|---:|---|
| `ETAPA_INVALIDA` | 400 | `etapa_id` fuera de la lista blanca. |
| `INFORME_INVALIDO` | 404 | `informe_id` fuera de la lista blanca. |
| `EJECUCION_EN_CURSO` | 409 | Ya hay una etapa o pipeline ejecutándose. |
| `MODELAR_BLOQUEADO` | 423 | Se intentó ejecutar `modelar` sin habilitación. |
| `ERROR_INTERNO` | 500 | Excepción no controlada. |

### 4.10. Atributos `data-*` para la actualización en vivo

Para que `app.js` actualice sin recargar, el HTML inicial debe incluir:

- Contenedor de etapa: `data-etapa="limpiar"` con hijos `data-campo="estado" | "hora" | "duracion" | "mensaje"`.
- Botón de etapa: `data-accion="ejecutar-etapa" data-etapa="limpiar"`.
- Botón de pipeline: `data-accion="ejecutar-pipeline"`.
- Contenedor del panel: `data-panel="base-datos"`, con `data-campo="filas"` por tabla y `data-cifra="filas-hechos" | "suma-precio"`.
- Pestañas: `data-pestana="inventario|bitacora|validacion"`.
- El estado de cada etapa debe llevar también `data-estado="sin_ejecutar|correcto|con_error"` para que el CSS cambie sin lógica en JS.

---

## 5. Rutas de Flask

**7 rutas propias + el servicio estático de Flask = 8 entradas.** No se agregan rutas fuera de esta tabla.

| # | Método | Ruta | Propósito | Datos que entrega | Errores |
|---:|---|---|---|---|---|
| 1 | GET | `/` | Pantalla principal. | Renderiza `index.html` con `etapas`, `estados`, `en_curso`, `habilitacion`, `estado_base`, `resumen_informes`, `ultima_ejecucion`, `urls`, `config_ui`. | 500 → `error.html`. |
| 2 | POST | `/api/etapas/<etapa_id>/ejecutar` | Lanza **una** etapa como proceso aparte. Responde de inmediato (202) y el trabajo sigue en un hilo. | `datos = {"en_curso": EnCurso, "estado": EstadoEtapa, "habilitacion": Habilitacion}` | 400 `ETAPA_INVALIDA`; 409 `EJECUCION_EN_CURSO`; 423 `MODELAR_BLOQUEADO` (solo `modelar`); 500 `ERROR_INTERNO`. |
| 3 | POST | `/api/pipeline/ejecutar` | Lanza las 4 etapas en orden y se detiene en la primera falla o en el bloqueo de Modelar. | `datos = {"en_curso": EnCurso, "etapas": ["perfilar","limpiar","validar","modelar"]}` | 409 `EJECUCION_EN_CURSO`; 500 `ERROR_INTERNO`. |
| 4 | GET | `/api/estado` | Estado consolidado para el polling. | `datos = {"etapas": list[EstadoEtapa], "en_curso": EnCurso, "habilitacion": Habilitacion, "ultima_ejecucion": UltimaEjecucion}` | 500 `ERROR_INTERNO`. |
| 5 | GET | `/api/base-datos` | Conteos de los 3 esquemas y las 2 cifras grandes. | `datos = EstadoBase` | Siempre 200; si la base está ocupada o falta, `disponible: false` + `error`. |
| 6 | GET | `/api/informes/<informe_id>` | Contenido de un informe para su pestaña. | `datos = Informe` (incluye `contenido_md` y `contenido_html`) | 404 `INFORME_INVALIDO`; 500 `ERROR_INTERNO`. |
| 7 | GET | `/informes/<informe_id>` | Abre un informe como página completa (enlace directo / nueva pestaña). | Renderiza `informe.html` con `informe`, `resumen_informes`, `habilitacion`. | 404 → `error.html`; 500 → `error.html`. |
| 8 | GET | `/static/<path:filename>` | Sirve `estilos.css` y `app.js`. | Archivo estático. | 404 de Flask. **No se implementa**: la provee Flask al crear la app con `static_folder="static"`. |

Notas de contrato:

- Las rutas 2 y 3 son **asíncronas**: responden 202 y el cliente consulta `/api/estado` cada 2 s mientras `en_curso.activo` sea `true`. No se usan redirecciones.
- Las rutas `/api/*` nunca devuelven HTML, ni siquiera en error.
- No existe ruta para editar etapas, informes ni datos: la app es de solo operación.
- Un `POST` repetido mientras hay ejecución devuelve 409 y **no** encola trabajo.

---

## 6. Reglas de negocio de la aplicación

### 6.1. Estado de cada etapa

Se calcula **solo** a partir del resultado real del proceso, nunca del contenido de los informes:

| Estado | Condición verificable |
|---|---|
| `sin_ejecutar` | No hay registro de ejecución para esa etapa en `estado_ejecucion.json`. |
| `correcto` | Última ejecución terminó con código de salida `0` y sin timeout. |
| `con_error` | Última ejecución terminó con código distinto de `0`, fue terminada por timeout, o no pudo lanzarse. |

Una etapa que falla conserva `con_error` hasta que se vuelva a ejecutar con éxito. Ejecutar una etapa **no** cambia el estado de las demás.

### 6.2. Hora y duración

- `hora` = instante de **inicio** de la última ejecución de esa etapa (no de fin), en hora local.
- `duracion_seg` = `terminada_en − iniciada_en` medida con `time.monotonic()` dentro del ejecutor, redondeada a 2 decimales. No se usa la diferencia de relojes de pared.
- En el pipeline completo, cada etapa registra su propia hora y duración; la etapa no ejecutada por un corte conserva su estado anterior.

### 6.3. Persistencia del estado

- Archivo: `app/estado/estado_ejecucion.json` (UTF-8, `ensure_ascii=False`, indentado).
- Esquema:

```json
{
  "version": 1,
  "actualizado_en": "2026-12-02T20:41:12",
  "etapas": {
    "perfilar": {"estado": "correcto", "hora": "...", "duracion_seg": 8.1, "codigo_salida": 0, "mensaje": null, "log_archivo": "..."},
    "limpiar":  {"estado": "sin_ejecutar", "hora": null, "duracion_seg": null, "codigo_salida": null, "mensaje": null, "log_archivo": null},
    "validar":  {"estado": "sin_ejecutar", "hora": null, "duracion_seg": null, "codigo_salida": null, "mensaje": null, "log_archivo": null},
    "modelar":  {"estado": "sin_ejecutar", "hora": null, "duracion_seg": null, "codigo_salida": null, "mensaje": null, "log_archivo": null}
  },
  "ultima_ejecucion": {"tipo": null, "iniciada_en": null, "terminada_en": null, "resultado": null, "etapa_fallida": null}
}
```

- Escritura **atómica**: escribir en `estado_ejecucion.json.tmp` y `os.replace` al archivo final, para que una lectura concurrente nunca vea JSON truncado.
- Si el archivo no existe o está corrupto, se regenera con el estado inicial `sin_ejecutar` y se registra el incidente en el log de la app (no se bloquea el arranque).
- No se persiste en `reportes/` ni en DuckDB: la base es de solo lectura y los informes pertenecen al pipeline.
- Los logs van a `app/estado/logs/<script>.log`, UTF-8, con truncado a los últimos **200 KB** por etapa (se conserva el final, que es donde está el error).

### 6.4. Habilitación del botón "4. Modelar"

Condición exacta y verificable:

```text
puede_modelar = existe(reportes/reporte_validacion.md)
                AND tamano > 0
                AND no contiene el token FALLIDA
```

- `existe`: `Path(...).is_file()`.
- Lectura con `encoding="utf-8-sig"` (tolera BOM) y `errors="replace"`.
- Detección: expresión regular `\bFALLIDA\b`, **sensible a mayúsculas**. No se busca en minúsculas ni la variante plural `FALLIDAS` (el `\b` final no coincide con la `S`), para no confundir prosa.
- `reglas_fallidas` = número de coincidencias encontradas (para el mensaje).
- `veredicto`: `sin_informe` si no existe o está vacío; `fallido` si hay ≥1 coincidencia; `aprobado` en caso contrario.
- La regla se evalúa **en cada petición** (portada, `/api/estado`, ejecución y pipeline), no se cachea, porque el script `03_validar.py` reescribe el informe.
- Se aplica en dos lugares: el controlador rechaza `POST .../modelar` con 423, y el pipeline vuelve a evaluar la regla **justo antes de la etapa 4**.
- La vista no decide: solo pinta `habilitacion.puede_modelar` y muestra `habilitacion.motivo`.

### 6.5. Lectura de la base en solo lectura

- Cada consulta abre su propia conexión: `duckdb.connect(RUTA_BD, read_only=True)`.
- Todas las consultas de un mismo panel (22 conteos + 2 cifras) se agrupan en **una** conexión y se cierra en un bloque `finally`, para no dejar el archivo bloqueado.
- Nunca se usa `connect()` en modo escritura desde la app; nunca se ejecuta DDL/DML.
- Si la conexión falla porque un script está escribiendo (DuckDB admite un solo escritor y bloquea lectores concurrentes), se captura la excepción y se devuelve `disponible: false` con un mensaje comprensible: `"La base está siendo usada por una etapa del pipeline. Vuelve a consultar cuando termine."`
- Las cifras grandes salen de `estrella.hechos_ventas`:
  - `filas_hechos_ventas` = `SELECT count(*) FROM estrella.hechos_ventas`.
  - `suma_precio` = `SELECT sum(precio) FROM estrella.hechos_ventas`, convertida a `float`/`Decimal` y formateada en español.

---

## 7. Ejecución de los scripts

### 7.1. Comando y proceso

- Comando exacto: `["uv", "run", "python", "pipeline/01_perfilar.py"]` (y análogos). En Windows se resuelve `uv` con `shutil.which("uv")` y, si no aparece, se usa `"uv"` y se reporta el fallo como `con_error`.
- `shell=False`, lista de argumentos (no cadena), para soportar la ruta con espacios y `_` del proyecto.
- `cwd` = raíz del proyecto (la carpeta que contiene `pipeline/`, `reportes/` y `olist.duckdb`), calculada desde `config.py`, nunca desde el directorio de trabajo heredado.
- Entorno: se copia `os.environ` y se fuerza `PYTHONUTF8=1` y `PYTHONIOENCODING=utf-8` para que la salida sea UTF-8 en Windows.
- `stdout` y `stderr` se capturan con `subprocess.run(..., capture_output=True, text=True, encoding="utf-8", errors="replace")`; no se muestran en la consola del servidor.
- Timeout: **600 s por etapa** (`TIMEOUT_ETAPA_SEG` en `config.py`). Al vencer, se mata el proceso, la etapa queda `con_error` con `codigo_salida: null` y mensaje `"Tiempo de espera agotado tras 600 s"`.
- Código de salida: `0` = correcto; cualquier otro = `con_error`.

### 7.2. Qué se muestra al usuario

- En la tarjeta de la etapa: estado, hora de inicio, duración y, si falló, `mensaje` (última línea útil de `stderr`).
- El detalle completo de `stdout`/`stderr` queda en `app/estado/logs/<script>.log`; la interfaz muestra la ruta del log y un enlace de texto, sin volcar miles de líneas.
- En el pipeline completo: se ve la etapa en curso, las pendientes y, al terminar, el resumen `ultima_ejecucion` con `resultado` y `etapa_fallida`.

### 7.3. Orden y corte del pipeline completo

1. `perfilar` → si falla, se detiene.
2. `limpiar` → si falla, se detiene.
3. `validar` → si falla, se detiene.
4. Revaluar `validacion.puede_modelar` con el informe recién generado:
   - si es `false`, **no** se ejecuta `modelar`; `ultima_ejecucion.resultado = "bloqueado"`, `etapa_fallida = "modelar"` y la interfaz muestra el `motivo`.
   - si es `true`, se ejecuta `modelar`.

Al detenerse, las etapas no ejecutadas conservan su estado anterior (no se marcan `con_error`).

### 7.4. Exclusión mutua

- Un `threading.Lock` global no bloqueante protege la ejecución. Si no se puede adquirir, se responde 409 `EJECUCION_EN_CURSO`.
- Solo hay **un** trabajo a la vez: una etapa suelta o el pipeline completo. El estado `en_curso` se publica en memoria y se refleja en `/api/estado`.
- Si el servidor se reinicia con un trabajo en curso, el estado persistido no debe quedar "activo": al arrancar, `en_curso` siempre es `activo: false` y la última ejecución se marca `interrumpido` si no tenía `terminada_en`.

---

## 8. Arranque, dependencias y configuración

### 8.1. `iniciar_app.bat` (raíz del proyecto, lo implementa el backend)

Estructura prevista:

```bat
@echo off
cd /d "%~dp0"
start "" /b cmd /c "timeout /t 3 /nobreak >nul & start "" http://localhost:5000"
uv run python app/main.py
```

- `cd /d "%~dp0"` fija la raíz aunque el usuario haga doble clic desde otra carpeta.
- El navegador se abre con 3 s de retraso, en paralelo, para dar tiempo a que Flask escuche.
- `uv run` sincroniza el entorno y ejecuta con el Python del proyecto.
- Cerrar la ventana de la consola detiene el servidor (comportamiento esperado y documentado en pantalla).

### 8.2. Dependencias (`pyproject.toml`)

- Se instalan **solo** con `uv add`, nunca con `pip`:
  - `uv add flask` → servidor web y Jinja.
  - `uv add markdown` → conversión de los informes `.md` a HTML con extensión `tables` (los informes usan tablas).
- `duckdb` y `pandas` ya están declarados y no se tocan.
- No se agregan dependencias de frontend (sin Node, sin CDN): CSS y JS propios y locales.
- `uv run python app/main.py` debe funcionar sin pasos manuales adicionales.

### 8.3. Configuración (`app/config.py`)

| Constante | Valor |
|---|---|
| `RAIZ_PROYECTO` | Ruta absoluta de la carpeta que contiene `pipeline/`, `reportes/`, `olist.duckdb`. |
| `RUTA_BD` | `RAIZ_PROYECTO / "olist.duckdb"`. |
| `RUTA_PIPELINE` | `RAIZ_PROYECTO / "pipeline"`. |
| `RUTA_REPORTES` | `RAIZ_PROYECTO / "reportes"`. |
| `RUTA_ESTADO` | `RAIZ_PROYECTO / "app" / "estado"`. |
| `RUTA_LOGS` | `RUTA_ESTADO / "logs"`. |
| `TIMEOUT_ETAPA_SEG` | `600`. |
| `INTERVALO_POLLING_MS` | `2000`. |
| `MAX_BYTES_LOG` | `204800`. |
| `HOST`, `PUERTO` | `"127.0.0.1"`, `5000`. |

---

## 9. Riesgos y decisiones abiertas

| # | Riesgo / decisión | Impacto | Decisión tomada |
|---:|---|---|---|
| 1 | **Ejecuciones simultáneas** (doble clic, dos pestañas). | Dos scripts escribiendo `olist.duckdb` a la vez fallan o corrompen la corrida. | Lock global no bloqueante + 409. Un solo trabajo a la vez. |
| 2 | **DuckDB con un escritor**: mientras un script escribe, la app no puede leer. | El panel de base puede fallar justo al terminar una etapa. | `disponible: false` con mensaje; el frontend reintenta al terminar la ejecución. Nunca se abre en modo escritura. |
| 3 | **Duración del pipeline completo**: 4 etapas secuenciales; la petición HTTP no puede esperar. | Timeout del navegador o del servidor. | Ejecución en hilo + respuesta 202 + polling cada 2 s. El estado se persiste, así que recargar la página no pierde información. |
| 4 | **Tamaño de los logs**: `stdout` de pandas/duckdb puede ser grande. | Disco y memoria. | Captura completa en memoria por etapa (los scripts son cortos) y truncado del archivo a 200 KB conservando el final. |
| 5 | **Codificación en Windows**: informes con tildes y salida de scripts en `cp1252`. | `UnicodeDecodeError` o acentos rotos. | Informes con `utf-8-sig`; subprocesos con `PYTHONUTF8=1`, `encoding="utf-8"`, `errors="replace"`. |
| 6 | **Detección de `FALLIDA` por texto**: un informe que mencione la palabra en prosa bloquearía Modelar. | Falso bloqueo (seguro, pero molesto). | Token exacto `\bFALLIDA\b` en mayúsculas; el validador debe usar el veredicto como palabra aislada. El bloqueo es *fail-safe*: ante duda, no modela. |
| 7 | **Ruta con espacios y OneDrive** (`Proyecto_ Market_ place`). | Fallos de `subprocess` o bloqueos de sincronización. | Lista de argumentos (sin `shell=True`), rutas absolutas con `pathlib`, escritura atómica del JSON de estado. |
| 8 | **Markdown con tablas y HTML embebido**. | Tablas ilegibles o inyección de HTML. | `markdown` con extensión `tables`; se escapa el HTML crudo de los informes antes de convertirlos. |
| 9 | **Estado inicial tras reiniciar la app**. | La UI podría mostrar `sin_ejecutar` aunque los informes existan. | Decisión: el estado refleja **ejecuciones desde la app**, no la fecha de los archivos. No se infiere del sistema de archivos. Documentado en la interfaz. |
| 10 | **`uv run` anidado** (la app ya corre bajo `uv run` y cada etapa vuelve a invocarlo). | ~0,5–1 s de sobrecarga por etapa y posible contención del lock del entorno. | Se acepta por cumplir la regla del proyecto. Si aparece contención, el backend puede usar `uv run --no-sync python ...` (sigue siendo `uv run`). |
| 11 | **Apertura del navegador antes de que Flask escuche**. | Página en blanco o error de conexión. | Retraso de 3 s en el `.bat`; el usuario puede recargar. |
| 12 | **Nombres de tablas**: `information_schema` incluiría vistas futuras. | Panel con tablas no previstas o conteos inconsistentes. | Lista blanca fija de 22 tablas (sección 4.5). |

---

## 10. Criterios de aceptación

### 10.1. Backend

1. `uv add flask markdown` ejecutado; `pyproject.toml` y `uv.lock` actualizados; nunca se usó `pip`.
2. Existen los 16 archivos de backend previstos (3 de raíz, 8 de `models/` y 5 de `controllers/`) y **exactamente** las 7 rutas propias de la sección 5 (más la estática de Flask).
3. `uv run python app/main.py` sirve `http://localhost:5000` y `GET /` responde 200 con todas las variables de la sección 4.8.
4. Cada botón ejecuta **su** script como proceso aparte (`uv run python pipeline/...`), con `cwd` en la raíz, y devuelve estado, hora y duración reales.
5. `POST /api/etapas/modelar/ejecutar` responde **423** si el informe falta o contiene `FALLIDA`, y **202** cuando está aprobado; se prueban los tres escenarios (`sin_informe`, `fallido`, `aprobado`).
6. El pipeline completo corre en orden 1→4 y se detiene en la primera falla; `ultima_ejecucion.etapa_fallida` identifica la etapa; si la validación bloquea, no ejecuta `modelar` y devuelve `resultado: "bloqueado"`.
7. Un segundo POST durante una ejecución responde **409** y no lanza nada.
8. `/api/base-datos` devuelve 22 tablas con filas exactas (crudo 550.759; limpio 545.762; estrella 348.352), `filas_hechos_ventas = 112650` y `suma_precio = 13591643.70`; coincide con la consulta directa a DuckDB.
9. La conexión DuckDB se abre siempre con `read_only=True` y se cierra en `finally`; se verifica que el archivo no queda bloqueado y que los conteos no cambian por usar la app.
10. `/api/informes/<id>` devuelve los 3 informes con `contenido_html` que conserva tablas y acentos; un id inválido responde 404 `INFORME_INVALIDO`.
11. Reiniciar la app deja `en_curso.activo = false` y conserva el estado previo de las etapas.
12. No se modificó ningún archivo de `pipeline/`, `reportes/`, `Insumos/` ni las plantillas.

### 10.2. Frontend

1. La pantalla principal muestra los 4 botones en el orden "1. Perfilar", "2. Limpiar", "3. Validar", "4. Modelar" y el botón "Ejecutar pipeline completo".
2. Al lado de cada botón se ven estado, hora de la última ejecución y duración; los tres estados se distinguen por **color y texto** (no solo color) y coinciden con `data-estado`.
3. El botón "4. Modelar" aparece deshabilitado cuando `habilitacion.puede_modelar` es `false`, y en pantalla se lee el `motivo` exacto del backend.
4. El panel "Estado de la base de datos" lista las 22 tablas de los 3 esquemas y muestra las dos cifras grandes formateadas (`112.650` y `13.591.643,70`), sin calcularlas en la plantilla.
5. Las tres pestañas (Inventario, Bitácora, Reporte de validación) muestran el contenido real de los informes, con tablas legibles, cargado desde `/api/informes/<id>`.
6. Mientras hay una ejecución, la interfaz muestra la etapa en curso y las pendientes, y se actualiza sola por polling; al terminar, el estado final queda visible sin recargar.
7. Se ve correctamente a 1366×768 sin desbordes horizontales ni texto ilegible.
8. Las plantillas no contienen consultas, `subprocess`, cálculos de fechas/duraciones ni reglas de habilitación; solo imprimen variables y usan `data-*`.
9. `app.js` no decide estados ni habilitaciones: solo envía POST y pinta la respuesta.

---

## 11. Resumen para los siguientes subagentes

- **backend:** implementa `app/__init__.py`, `app/main.py`, `app/config.py`, los 8 archivos de `models/`, los 5 de `controllers/`, `iniciar_app.bat`; instala `flask` y `markdown` con `uv add`; respeta las 7 rutas y los sobres JSON al pie de la letra.
- **frontend:** implementa `base.html`, `index.html`, `informe.html`, `error.html`, los 4 partials, `estilos.css` y `app.js`; consume solo las variables y los `data-*` de este documento; no agrega rutas ni lógica.
- Ambos pueden trabajar en paralelo: el contrato de datos (sección 4) y el de rutas (sección 5) son suficientes para no necesitar coordinación directa.
