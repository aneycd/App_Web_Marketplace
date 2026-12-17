# Publicación del modelo estrella en Supabase

**Fecha y hora de publicación:** 2026-12-09, entre 19:31 y 19:37 (hora local de la máquina).
**Motor de destino:** Supabase sobre PostgreSQL 17.12.
**Host del destino:** `aws-2-us-east-1.pooler.supabase.com` · base `postgres`.
**Origen:** `olist.duckdb`, esquema `estrella`, leído con `read_only=True`.
**Script:** `pipeline/05_publicar_supabase.py`, ejecutado con `uv run python pipeline/05_publicar_supabase.py`.

La conexión se estableció con `sslmode=require` añadido en memoria (la cadena del `.env` no lo traía) y sin reescribir el archivo `.env`.

---

## 1. Tabla comparativa DuckDB vs Supabase

| Tabla | Filas en DuckDB | Filas en Supabase | Coincide |
|---|---:|---:|---|
| `dim_cliente` | 99.441 | 99.441 | SÍ |
| `dim_producto` | 32.951 | 32.951 | SÍ |
| `dim_vendedor` | 3.095 | 3.095 | SÍ |
| `dim_fecha` | 774 | 774 | SÍ |
| `dim_pedido` | 99.441 | 99.441 | SÍ |
| `hechos_ventas` | 112.650 | 112.650 | SÍ |
| **Total** | **348.352** | **348.352** | **SÍ** |

## 2. Suma de `precio` en `hechos_ventas`

| Lado | Suma de `precio` |
|---|---:|
| DuckDB (`estrella.hechos_ventas`) | 13.591.643,70 |
| Supabase (`estrella.hechos_ventas`) | 13.591.643,70 |
| Diferencia | 0,00 |

**Coincide: SÍ.** Verificación consultada con `sum(precio)` en ambos motores dentro del propio script y repetida de forma independiente después de la carga. En Supabase el mínimo es 0,85 y el máximo 6.735,00.

---

## 3. Tipos creados por tabla

| Tabla | Columnas y tipos en PostgreSQL |
|---|---|
| `dim_cliente` | `id_cliente TEXT PRIMARY KEY`, `id_cliente_unico TEXT`, `ciudad TEXT`, `estado TEXT` |
| `dim_producto` | `id_producto TEXT PRIMARY KEY`, `categoria TEXT`, `categoria_ingles TEXT`, `peso_gramos INTEGER` |
| `dim_vendedor` | `id_vendedor TEXT PRIMARY KEY`, `ciudad TEXT`, `estado TEXT` |
| `dim_fecha` | `fecha DATE PRIMARY KEY`, `anio INTEGER`, `trimestre INTEGER`, `mes INTEGER`, `dia INTEGER`, `dia_semana INTEGER` |
| `dim_pedido` | `id_pedido TEXT PRIMARY KEY`, `estado TEXT`, `tipo_pago_principal TEXT`, `total_pagado NUMERIC(12,2)`, `n_pagos INTEGER`, `calificacion INTEGER`, `dias_entrega INTEGER`, `entrega_tardia BOOLEAN`, `fecha_inconsistente BOOLEAN` |
| `hechos_ventas` | `id_pedido TEXT`, `numero_item INTEGER`, `id_cliente TEXT`, `id_producto TEXT`, `id_vendedor TEXT`, `fecha_compra DATE`, `precio NUMERIC(12,2)`, `flete NUMERIC(12,2)`, `total NUMERIC(12,2)` |

Precisión y escala confirmadas en `information_schema.columns`: los cuatro montos son `numeric` con precisión 12 y escala 2.

### Llaves

| Tabla | Llave primaria |
|---|---|
| `dim_cliente` | (`id_cliente`) |
| `dim_producto` | (`id_producto`) |
| `dim_vendedor` | (`id_vendedor`) |
| `dim_fecha` | (`fecha`) |
| `dim_pedido` | (`id_pedido`) |
| `hechos_ventas` | (`id_pedido`, `numero_item`) |

La llave `(id_pedido, numero_item)` de `hechos_ventas` fija el grano declarado —un producto dentro de un pedido— y es **adicional** a las llaves de las dimensiones: no sustituye ni reemplaza las claves foráneas, solo impide duplicar filas del grano.

### Índices en `estrella.hechos_ventas`

| Índice | Columna |
|---|---|
| `idx_hechos_ventas_fecha_compra` | `fecha_compra` |
| `idx_hechos_ventas_id_pedido` | `id_pedido` |
| `idx_hechos_ventas_id_cliente` | `id_cliente` |
| `idx_hechos_ventas_id_producto` | `id_producto` |
| `idx_hechos_ventas_id_vendedor` | `id_vendedor` |

Todos se crearon con `CREATE INDEX IF NOT EXISTS`, además del índice único implícito de la llave primaria (`hechos_ventas_pkey`).

---

## 4. Alcance de la escritura en el destino

- Solo se creó y escribió el esquema **`estrella`** (`CREATE SCHEMA IF NOT EXISTS estrella` + 6 tablas).
- El esquema `public` quedó **vacío**: 0 tablas base, verificado con `information_schema.tables`. No se creó, alteró ni borró nada allí.
- No se tocó ningún otro esquema ni ninguna otra tabla u objeto del proyecto Supabase.
- Cada tabla se reconstruyó con `DROP TABLE IF EXISTS` + `CREATE TABLE` y se insertó con `psycopg2.extras.execute_values` en lotes de 5.000 filas.
- Toda la publicación (DDL, inserciones e índices) se ejecutó dentro de **una sola transacción** con `COMMIT` al final; ante cualquier error se hace `rollback`, de modo que nunca quedan tablas a medias.

## 5. Integridad del origen

- `olist.duckdb` se abrió únicamente con `duckdb.connect(..., read_only=True)`. La fecha de modificación del archivo sigue siendo **2026-12-02 20:44:43**, anterior a esta entrega: el archivo no se modificó.
- El script no lee del esquema `crudo` ni del esquema `limpio`; solo consulta `estrella`.
- Conteos locales comprobados después de publicar: `crudo` 8 tablas / 550.759 filas, `limpio` 8 tablas / 545.762 filas, `estrella` 6 tablas / 348.352 filas. Sin cambios.
- `Insumos/` no se abrió ni se modificó.

---

## 6. Ejecuciones y re-ejecutabilidad

| Corrida | Comando | Duración | Resultado |
|---|---|---:|---|
| 1.ª | `uv run python pipeline/05_publicar_supabase.py` | 91,1 s | Publicación correcta, 6/6 tablas coinciden |
| 2.ª | `uv run python pipeline/05_publicar_supabase.py` | 90,5 s | Publicación correcta, 6/6 tablas coinciden |

La re-ejecución se completó sin errores: el `DROP TABLE IF EXISTS` + `CREATE TABLE` reconstruye cada tabla desde cero y la verificación final vuelve a coincidir. Tiempos por tabla en la primera corrida: `dim_cliente` 18,4 s, `dim_producto` 5,4 s, `dim_vendedor` 0,8 s, `dim_fecha` 0,4 s, `dim_pedido` 18,5 s, `hechos_ventas` 40,8 s (la mayor parte es latencia de red hacia el pooler de Supabase).

## 7. Incidencias y advertencias

- La `DATABASE_URL` del `.env` no incluía `sslmode`; el script lo agregó en memoria al conectar. El archivo `.env` no se reescribió.
- La conexión usa el *pooler* de Supabase (`...pooler.supabase.com`), no la conexión directa. La carga funcionó sin incidencias.
- Se fijó `statement_timeout` e `idle_in_transaction_session_timeout` en 600 s para la sesión, de modo que una carga larga no sea interrumpida por los límites del plan gratuito.
- No hubo avisos de psycopg2 ni errores de conexión.
- Tamaño ocupado: `estrella.hechos_ventas` 44 MB; total del esquema `estrella` 82 MB; base de datos completa 92 MB. Queda holgadamente dentro de los 500 MB del plan gratuito de Supabase, pero conviene vigilarlo si se agregan más réplicas o históricos.
- Los tipos nativos de DuckDB (`int`, `Decimal`, `datetime.date`, `bool`, `str`) se convirtieron de forma defensiva con un saneador que transforma `NaN`, `NaT`, `pd.NA` y tipos de numpy a tipos nativos de Python o `None`; no se insertó ningún valor nulo inválido.

## 8. Confirmación de no exposición de secretos

- La cadena de conexión completa, el usuario y la contraseña **no** se imprimieron en la salida del script, ni se escribieron en este informe, ni en el código, ni en `reportes/plan_de_trabajo.md`.
- El script solo muestra host y nombre de la base (`aws-2-us-east-1.pooler.supabase.com/postgres`).
- Los mensajes de error de `psycopg2` se filtran con una función de redacción que sustituye la URL, el `netloc`, el usuario y la contraseña por `***` antes de imprimirlos.
- El contenido del archivo `.env` no se mostró en ningún momento.
