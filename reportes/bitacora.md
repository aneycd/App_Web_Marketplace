# Bitácora de limpieza — esquema `limpio`

**Proyecto:** pipeline de datos Olist
**Etapa:** 2 de 7 — limpiador
**Fecha:** 2026-12-02
**Base de datos:** `olist.duckdb`
**Script que construye la capa:** `pipeline/02_limpiar.py` (ejecutado con `uv run python pipeline/02_limpiar.py`)
**Origen:** únicamente el esquema `crudo`. El esquema `crudo` y la carpeta `Insumos/` no se modificaron.
**Métricas exactas de la corrida:** `reportes/_metricas_limpio.json` (generado por el mismo script).

Este documento registra **todas** las transformaciones aplicadas entre `crudo` y `limpio`, con la tabla, la columna, qué se hizo, por qué y cuántas filas se vieron afectadas. No se tomó ninguna decisión de limpieza que no estuviera aprobada; las incidencias que quedaron fuera de las decisiones aprobadas se reportan en la sección 5 y no se corrigieron.

---

## 0. Resumen de filas: `crudo` → `limpio`

| Tabla | Filas en `crudo` | Filas en `limpio` | Diferencia | Motivo de la diferencia |
|---|---:|---:|---:|---|
| `pedidos` | 99.441 | 99.441 | 0 | Sin borrado (se agregó `fecha_inconsistente`, decisión 7). |
| `clientes` | 99.441 | 99.441 | 0 | Sin borrado (solo normalización de ciudad y estado, decisión 6). |
| `items` | 112.650 | 112.650 | 0 | Sin borrado (solo renombres y tipos). |
| `pagos` | 103.886 | 99.440 | −4.446 | Agregación a una fila por pedido (decisión 5). |
| `resenas` | 99.224 | 98.673 | −551 | Una fila por pedido (decisión 4). |
| `productos` | 32.951 | 32.951 | 0 | Sin borrado (categoría y traducción, decisión 3). |
| `vendedores` | 3.095 | 3.095 | 0 | Sin borrado (normalización de ciudad y estado, decisión 6). |
| `traduccion` | 71 | 71 | 0 | Tabla de apoyo conservada con nombres en español. |
| **Total** | **550.759** | **545.762** | **−4.997** | Solo por las agregaciones de `pagos` y `resenas`. |

Solo `pagos` y `resenas` cambian de número de filas, porque las decisiones 4 y 5 piden una fila por pedido. `pedidos` e `items` conservan exactamente sus 99.441 y 112.650 filas.

---

## 1. Equivalencias de nombres (decisión 1)

Todos los nombres del esquema `limpio` son español, minúscula y sin tildes. La tabla siguiente contiene la equivalencia de **cada** columna del crudo, incluidas las que no estaban listadas explícitamente en la decisión 1.

### 1.1. `pedidos`

| Columna en `crudo` | Columna en `limpio` | Tipo en `limpio` |
|---|---|---|
| `order_id` | `id_pedido` | `VARCHAR` |
| `customer_id` | `id_cliente` | `VARCHAR` |
| `order_status` | `estado` | `VARCHAR` |
| `order_purchase_timestamp` | `fecha_compra` | `TIMESTAMP` |
| `order_approved_at` | `fecha_aprobacion` | `TIMESTAMP` |
| `order_delivered_carrier_date` | `fecha_despacho` | `TIMESTAMP` |
| `order_delivered_customer_date` | `fecha_entrega` | `TIMESTAMP` |
| `order_estimated_delivery_date` | `fecha_estimada` | `TIMESTAMP` |
| — (nueva) | `fecha_inconsistente` | `BOOLEAN` |

### 1.2. `clientes`

| Columna en `crudo` | Columna en `limpio` | Tipo en `limpio` |
|---|---|---|
| `customer_id` | `id_cliente` | `VARCHAR` |
| `customer_unique_id` | `id_cliente_unico` | `VARCHAR` |
| `customer_zip_code_prefix` | `prefijo_codigo_postal` | `VARCHAR` |
| `customer_city` | `ciudad` | `VARCHAR` |
| `customer_state` | `estado` | `VARCHAR` |

### 1.3. `items`

| Columna en `crudo` | Columna en `limpio` | Tipo en `limpio` |
|---|---|---|
| `order_id` | `id_pedido` | `VARCHAR` |
| `order_item_id` | `numero_item` | `INTEGER` |
| `product_id` | `id_producto` | `VARCHAR` |
| `seller_id` | `id_vendedor` | `VARCHAR` |
| `shipping_limit_date` | `fecha_limite_envio` | `TIMESTAMP` |
| `price` | `precio` | `DECIMAL(12,2)` |
| `freight_value` | `flete` | `DECIMAL(12,2)` |

### 1.4. `pagos`

| Origen en `crudo` | Columna en `limpio` | Tipo en `limpio` | Tratamiento |
|---|---|---|---|
| `order_id` | `id_pedido` | `VARCHAR` | Clave de la agregación. |
| `payment_value` (suma por pedido) | `total_pagado` | `DECIMAL(12,2)` | Suma de todos los pagos del pedido. |
| `payment_sequential` (conteo por pedido) | `n_pagos` | `INTEGER` | Cantidad de pagos del pedido. |
| `payment_type` (del pago de mayor valor) | `tipo_pago_principal` | `VARCHAR` | Tipo del pago de mayor valor. |
| `payment_installments` | — | — | No se conserva: la tabla se agrega a grano de pedido (decisión 5). |

### 1.5. `resenas`

| Origen en `crudo` | Columna en `limpio` | Tipo en `limpio` | Tratamiento |
|---|---|---|---|
| `order_id` | `id_pedido` | `VARCHAR` | Clave de la deduplicación. |
| `review_score` | `calificacion` | `INTEGER` | Nota de la reseña conservada. |
| `review_answer_timestamp` | `fecha_respuesta` | `TIMESTAMP` | Fecha de respuesta de la reseña conservada. |
| `review_id` | — | — | Solo se usa para el desempate determinista; no se conserva. |
| `review_creation_date` | — | — | Solo se usa como segundo criterio de desempate; no se conserva. |
| `review_comment_title` | — | — | Fuera de las columnas exactas pedidas en la decisión 4. |
| `review_comment_message` | — | — | Fuera de las columnas exactas pedidas en la decisión 4. |

### 1.6. `productos`

| Columna en `crudo` | Columna en `limpio` | Tipo en `limpio` |
|---|---|---|
| `product_id` | `id_producto` | `VARCHAR` |
| `product_category_name` | `categoria` | `VARCHAR` |
| — (nueva, desde `traduccion`) | `categoria_ingles` | `VARCHAR` |
| `product_name_lenght` | `longitud_nombre` | `VARCHAR` |
| `product_description_lenght` | `longitud_descripcion` | `VARCHAR` |
| `product_photos_qty` | `cantidad_fotos` | `VARCHAR` |
| `product_weight_g` | `peso_gramos` | `VARCHAR` |
| `product_length_cm` | `largo_cm` | `VARCHAR` |
| `product_height_cm` | `alto_cm` | `VARCHAR` |
| `product_width_cm` | `ancho_cm` | `VARCHAR` |

Los nombres mal escritos en el origen (`product_name_lenght`, `product_description_lenght`) se corrigen en `limpio` como `longitud_nombre` y `longitud_descripcion`; la equivalencia queda en esta tabla. Las medidas y conteos de producto se conservan como texto porque la decisión 2 solo pidió convertir fechas, montos, calificación y número de ítem.

### 1.7. `vendedores`

| Columna en `crudo` | Columna en `limpio` | Tipo en `limpio` |
|---|---|---|
| `seller_id` | `id_vendedor` | `VARCHAR` |
| `seller_zip_code_prefix` | `prefijo_codigo_postal` | `VARCHAR` |
| `seller_city` | `ciudad` | `VARCHAR` |
| `seller_state` | `estado` | `VARCHAR` |

### 1.8. `traduccion` (tabla de apoyo)

| Columna en `crudo` | Columna en `limpio` | Tipo en `limpio` |
|---|---|---|
| `product_category_name` | `categoria` | `VARCHAR` |
| `product_category_name_english` | `categoria_ingles` | `VARCHAR` |

Se conserva en `limpio` con 71 filas para que la traducción siga siendo auditable y para que la etapa 4 pueda construir la dimensión de categoría sin volver a `crudo`.

**Total:** 44 columnas en el esquema `limpio`, de las cuales 37 son equivalencias directas del crudo, 5 son derivadas (3 de la agregación de pagos: `total_pagado`, `n_pagos`, `tipo_pago_principal`; y 2 de la reseña: `calificacion`, `fecha_respuesta`) y 2 son columnas nuevas (`categoria_ingles`, `fecha_inconsistente`). No hay nombres duplicados dentro de una tabla.

---

## 2. Decisiones aplicadas

### Decisión 1 — Nombres de columnas en español

| Tabla | Columna(s) | Qué se hizo | Por qué | Filas afectadas |
|---|---|---|---|---|
| `pedidos`, `clientes`, `items`, `pagos`, `resenas`, `productos`, `vendedores`, `traduccion` | Todas las columnas conservadas | Se renombraron a español, minúscula, sin tildes y sin espacios, según las tablas de la sección 1. Se aplicaron los 7 renombres obligatorios (`order_id`→`id_pedido`, `customer_id`→`id_cliente`, `product_id`→`id_producto`, `seller_id`→`id_vendedor`, `price`→`precio`, `freight_value`→`flete`, `order_status`→`estado`) en todas las tablas donde aparecen. | Es la convención obligatoria de los esquemas `limpio` y `estrella` y evita mezclar idiomas en el modelo. | 44 columnas; afecta a todas las filas de la capa: 545.762 filas en `limpio`. |

El renombre no altera valores ni número de filas: es un cambio de metadatos.

### Decisión 2 — Tipos de dato

| Tabla | Columna(s) | Qué se hizo | Por qué | Filas afectadas |
|---|---|---|---|---|
| `pedidos` | `fecha_compra`, `fecha_aprobacion`, `fecha_despacho`, `fecha_entrega`, `fecha_estimada` | `VARCHAR` → `TIMESTAMP` con `TRY_CAST`. Cadena vacía pasa a `NULL`. | Las fechas del origen son texto `YYYY-MM-DD HH:MM:SS`; para filtrar y calcular plazos deben ser fecha/hora. | 99.441 filas (5 columnas por fila). |
| `items` | `fecha_limite_envio` | `VARCHAR` → `TIMESTAMP`. | Ídem. | 112.650 filas. |
| `resenas` | `fecha_respuesta` | `VARCHAR` → `TIMESTAMP`. | Ídem. | 98.673 filas. |
| `items` | `precio`, `flete` | `VARCHAR` → `DECIMAL(12,2)`. | Los montos deben ser numéricos exactos al centavo (BRL). | 112.650 filas (2 columnas por fila). |
| `pagos` | `total_pagado` | Suma en `DECIMAL(12,2)`. | Monto agregado por pedido con precisión de centavos. | 99.440 filas. |
| `items` | `numero_item` | `VARCHAR` → `INTEGER`. | Es un ordinal de ítem dentro del pedido. | 112.650 filas. |
| `resenas` | `calificacion` | `VARCHAR` → `INTEGER`. | Es una nota entera de 1 a 5. | 98.673 filas. |

Conversión de celdas vacías a `NULL` (no se imputó ningún valor):

| Tabla | Columna | Valores nulos en `limpio` |
|---|---|---:|
| `pedidos` | `fecha_aprobacion` | 160 |
| `pedidos` | `fecha_despacho` | 1.783 |
| `pedidos` | `fecha_entrega` | 2.965 |

`fecha_compra` y `fecha_estimada` no tienen nulos (99.441 cada una). `items.fecha_limite_envio` y `resenas.fecha_respuesta` tampoco.

Comprobación de montos: la suma de `precio` es **13.591.643,70** BRL, la de `flete` **2.256.599,44** BRL y la de `total_pagado` **16.008.872,12** BRL, idénticas a las del inventario sobre `crudo`. No se redondeó ni se perdió ningún centavo.

### Decisión 3 — Categorías de producto y traducción

| Tabla | Columna(s) | Qué se hizo | Por qué | Filas afectadas |
|---|---|---|---|---|
| `productos` | `categoria` | Donde `product_category_name` venía vacío se escribió `'sin_categoria'`. | Permite conservar los productos con una categoría explícita y comparable, sin inventar una categoría comercial. | **610** filas. |
| `productos` | `categoria_ingles` (nueva) | Se agregó la traducción desde `crudo.traduccion`. Si la categoría no tiene traducción se conserva el nombre original en portugués. | El tablero necesita etiquetas legibles sin perder trazabilidad del origen. | 32.951 filas; de ellas **13** quedan con el nombre original por falta de traducción. |

- Categorías distintas en `limpio.productos`: **74** (73 del origen + `sin_categoria`).
- Categorías **sin traducción**: **2**, con **13 productos**:

| Categoría | Productos |
|---|---:|
| `pc_gamer` | 3 |
| `portateis_cozinha_e_preparadores_de_alimentos` | 10 |

- Los 610 productos con `categoria = 'sin_categoria'` tienen `categoria_ingles = 'sin_categoria'`: no se inventó traducción para ellos.
- Hay 7 categorías que **sí** tienen traducción pero cuyo texto en inglés coincide con el portugués (`audio`, `consoles_games`, `cool_stuff`, `dvds_blu_ray`, `la_cuisine`, `market_place`, `pet_shop`), en total 2.045 productos. No es un error de carga: la fuente repite el nombre.

### Decisión 4 — Una reseña por pedido

| Tabla | Columna(s) | Qué se hizo | Por qué | Filas afectadas |
|---|---|---|---|---|
| `resenas` | `id_pedido`, `calificacion`, `fecha_respuesta` | Se conservó **una sola fila por pedido**: la de `review_answer_timestamp` más reciente. Desempate determinista: `review_answer_timestamp` DESC → `review_creation_date` DESC → `review_id` ASC. | Unir reseñas sin agregar multiplica filas y distorsiona promedios; la reseña más reciente es la respuesta vigente del cliente. | 99.224 filas de entrada → **98.673** de salida; se descartan **551 filas** de 547 pedidos. |

- Pedidos con más de una reseña en el origen: **547**; máximo de reseñas por pedido: **3**.
- Verificación: **0** pedidos con más de una fila en `limpio.resenas`.
- La tabla resultante tiene exactamente las columnas pedidas: `id_pedido`, `calificacion`, `fecha_respuesta`. Los comentarios y el `review_id` no se conservan porque la decisión 4 fija esas tres columnas; el `review_id` solo se usa para desempatar.

### Decisión 5 — Un pago agregado por pedido

| Tabla | Columna(s) | Qué se hizo | Por qué | Filas afectadas |
|---|---|---|---|---|
| `pagos` | `id_pedido`, `total_pagado`, `n_pagos`, `tipo_pago_principal` | Se agregó a una fila por pedido: suma de `payment_value`, cantidad de pagos y `payment_type` del pago de mayor valor. Desempate determinista: `payment_value` DESC → `payment_sequential` ASC → `payment_type` ASC. | Varios pagos por pedido multiplican filas al unir con ítems y reseñas; el tipo principal resume el medio de pago dominante. | 103.886 filas de entrada → **99.440** de salida; se agregan **4.446 filas**. |

- Pedidos con más de un pago: **2.961**; máximo de pagos por pedido: **29**.
- Verificación: **0** pedidos con más de una fila en `limpio.pagos`.
- La suma de `total_pagado` (16.008.872,12 BRL) coincide con la suma de `payment_value` en `crudo`.
- Distribución de `tipo_pago_principal`: `credit_card` 74.975; `boleto` 19.784; `voucher` 3.151; `debit_card` 1.527; `not_defined` 3.
- Hay **3 pedidos** cuyos pagos suman 0,00 (todos los pagos valen 0,00). No se imputó ningún valor: el `tipo_pago_principal` se resolvió con el desempate definido y `total_pagado` queda en 0,00.

### Decisión 6 — Normalización de ciudades y estados

| Tabla | Columna(s) | Qué se hizo | Por qué | Filas afectadas |
|---|---|---|---|---|
| `vendedores` | `ciudad` | Si la ciudad trae `/`, `,` o `\`, se conserva solo el texto anterior al primer signo; luego se aplica `lower(trim(...))`. | El origen mezcla ciudad con estado o país en la misma celda; el corte deja el nombre del municipio. | 3.095 filas procesadas; **18** filas cambian de valor. |
| `vendedores` | `estado` | `upper(trim(...))`. | Unificar el código de estado de dos letras. | 3.095 filas procesadas; **0** cambian (ya venían en mayúscula). |
| `clientes` | `ciudad` | `lower(trim(...))`. | Unificar la ciudad para agrupar y unir sin duplicados por mayúsculas o espacios. | 99.441 filas procesadas; **0** cambian (ya venían en minúscula y sin espacios sobrantes). |
| `clientes` | `estado` | `upper(trim(...))`. | Unificar el código de estado. | 99.441 filas procesadas; **0** cambian. |
| `clientes` | `id_cliente_unico` | `customer_unique_id` renombrado; se conserva para analizar personas recurrentes. | `id_cliente` es 1:1 con pedidos; la persona se identifica con `customer_unique_id`. | 99.441 filas. |

Ejemplos de los 18 valores corregidos en `vendedores.ciudad`:

| Valor en `crudo` | Valor en `limpio` |
|---|---|
| `auriflama/sp` | `auriflama` |
| `barbacena/ minas gerais` | `barbacena` |
| `carapicuiba / sao paulo` | `carapicuiba` |
| `mogi das cruzes / sp` | `mogi das cruzes` |
| `novo hamburgo, rio grande do sul, brasil` | `novo hamburgo` |
| `rio de janeiro \rio de janeiro` | `rio de janeiro` |
| `santo andre/sao paulo` | `santo andre` |
| `sbc/sp` | `sbc` |

La normalización reduce las ciudades distintas de vendedor de 611 a 594 y mantiene en 4.119 las de cliente.

### Decisión 7 — Marca de fechas inconsistentes

| Tabla | Columna(s) | Qué se hizo | Por qué | Filas afectadas |
|---|---|---|---|---|
| `pedidos` | `fecha_inconsistente` (nueva, `BOOLEAN`) | `true` cuando `fecha_despacho < fecha_compra` o `fecha_entrega < fecha_despacho`. Si falta alguna de las fechas necesarias, el valor es `false`. Los pedidos se marcan, no se borran. | Deja evidencia auditable de incoherencias temporales sin perder pedidos del análisis. | **189** filas con `true`; 99.252 con `false`. |

Desglose exacto de los 189 pedidos marcados:

| Caso | Pedidos |
|---|---:|
| Despacho anterior a la compra | 166 |
| Entrega anterior al despacho | 23 |
| Ambos casos a la vez | 0 |
| **Total con `fecha_inconsistente = true`** | **189** |

Por estado: 188 `delivered` y 1 `shipped`. Los 1.783 pedidos sin fecha de despacho (y los que no tienen fecha de entrega) quedan con `false`, según la regla acordada; no se imputaron fechas.

---

## 3. Verificaciones ejecutadas por el script

El script falla si alguna de estas condiciones no se cumple:

| Verificación | Resultado |
|---|---|
| `limpio.pedidos` conserva 99.441 filas | Correcto |
| `limpio.items` conserva 112.650 filas | Correcto |
| `limpio.resenas` tiene 98.673 filas y 0 pedidos duplicados | Correcto |
| `limpio.pagos` tiene 99.440 filas y 0 pedidos duplicados | Correcto |
| Productos con `categoria = 'sin_categoria'` | 610 |
| Pedidos con `fecha_inconsistente = true` | 189 |
| Categorías sin traducción | `pc_gamer` y `portateis_cozinha_e_preparadores_de_alimentos` |
| Suma de `precio` / `flete` / `total_pagado` | 13.591.643,70 / 2.256.599,44 / 16.008.872,12 |
| Todas las columnas `fecha_*` son `TIMESTAMP` (salvo `fecha_inconsistente`, que es `BOOLEAN`) | Correcto |
| `precio`, `flete` y `total_pagado` son `DECIMAL(12,2)` | Correcto |
| Huella del esquema `crudo` (filas, columnas y columnas de texto) igual antes y después | Correcto |

Unicidad de claves en `limpio` (comprobada por consulta directa):

| Tabla | Clave | Filas | Claves distintas | Nulos en la clave |
|---|---|---:|---:|---:|
| `pedidos` | `id_pedido` | 99.441 | 99.441 | 0 |
| `clientes` | `id_cliente` | 99.441 | 99.441 | 0 |
| `items` | (`id_pedido`, `numero_item`) | 112.650 | 112.650 | 0 |
| `pagos` | `id_pedido` | 99.440 | 99.440 | — |
| `resenas` | `id_pedido` | 98.673 | 98.673 | — |
| `productos` | `id_producto` | 32.951 | 32.951 | — |
| `vendedores` | `id_vendedor` | 3.095 | 3.095 | — |
| `traduccion` | `categoria` | 71 | 71 | — |

---

## 4. Conservación de filas y del esquema `crudo`

- **No se eliminó ninguna fila de `pedidos`** (99.441 → 99.441) **ni de `items`** (112.650 → 112.650).
- No se eliminaron pedidos cancelados (`canceled` 625), no disponibles (`unavailable` 609), sin ítems (775), sin pago (1) ni sin reseña (768). Se comprobó en `limpio`: 775 pedidos sin ítems, 1 sin pago y 768 sin reseña, los mismos valores del inventario.
- Las únicas filas que no pasan a `limpio` son las de `pagos` (4.446) y `resenas` (551), que la decisión 4 y la decisión 5 mandan agregar a una fila por pedido. Están explicadas en las secciones 2.4 y 2.5.
- El esquema `crudo` no se modificó: el script compara filas, cantidad de columnas y cantidad de columnas de texto de las 8 tablas crudas antes y después, y falla si algo cambia. Los conteos siguen en 99.441 / 99.441 / 112.650 / 103.886 / 99.224 / 32.951 / 3.095 / 71.
- `Insumos/` no se abrió para escritura en esta etapa.
- No se usó `pip`; la ejecución fue con `uv run`.

---

## 5. Incidencias y decisiones técnicas

1. **Ciudad de vendedor puramente numérica (no corregida).** Un vendedor tiene `seller_city = '4482255'`. La decisión 6 solo manda cortar en `/`, `,` o `\`, y ese valor no contiene ninguno de los tres, así que queda igual en `limpio.vendedores.ciudad`. Se reporta para que el usuario decida si se descarta, se imputa o se conserva; no se tocó por iniciativa propia. Afecta a 1 fila de 3.095.
2. **Medidas de producto conservadas como texto.** Las columnas `longitud_nombre`, `longitud_descripcion`, `cantidad_fotos`, `peso_gramos`, `largo_cm`, `alto_cm` y `ancho_cm` se conservan como `VARCHAR`, tal como llegan, porque la decisión 2 solo pidió convertir fechas, montos, calificación y número de ítem. No se imputó ningún valor ni se borró ninguna fila; las celdas vacías siguen siendo cadena vacía (610 productos sin nombre/descripción/fotos y 2 sin dimensiones).
3. **`prefijo_codigo_postal` se conserva como texto.** Son prefijos de código postal con ceros a la izquierda; convertirlos a número perdería información. No se pidió cambio de tipo para esta columna.
4. **Fechas sin zona horaria.** El origen no trae zona; se mantiene `TIMESTAMP` sin zona, tal como llega, para no inventar una conversión.
5. **Celdas vacías.** Solo se convierten a `NULL` cuando la columna pasa a fecha, número o decimal. Las columnas de texto conservadas no tenían celdas vacías, salvo `product_category_name`, que se resolvió con `'sin_categoria'` según la decisión 3.
6. **Tabla de apoyo `limpio.traduccion`.** Se conserva con 71 filas y nombres en español para que la traducción de categorías siga siendo auditable y para que la etapa 4 no tenga que volver a `crudo`. No es una tabla de hechos ni cambia ningún conteo.
7. **Desempates deterministas.** En `resenas` se usa `review_answer_timestamp` DESC → `review_creation_date` DESC → `review_id` ASC. En `pagos` se usa `payment_value` DESC → `payment_sequential` ASC → `payment_type` ASC. Con esto, dos corridas seguidas producen exactamente las mismas filas.
8. **Re-ejecución.** `pipeline/02_limpiar.py` usa `CREATE OR REPLACE TABLE` para las 8 tablas y elimina cualquier tabla sobrante del esquema `limpio` antes de reconstruirlo. Se ejecutó dos veces seguidas con `uv run`: la segunda corrida terminó sin error y el archivo de métricas quedó idéntico byte a byte.
9. **Observación para el validador (no es un error de esta etapa).** Siguen existiendo las diferencias entre la suma de ítems más flete y la suma de pagos por pedido que midió el inventario (639 pedidos con diferencia al centavo según la definición del perfilador). No se corrigió ningún monto en esta etapa: la tolerancia es una decisión de la validación.

---

# Etapa 4 — Modelo estrella

**Proyecto:** pipeline de datos Olist
**Etapa:** 4 de 7 — modelador
**Fecha:** 2026-12-02
**Base de datos:** `olist.duckdb`
**Script que construye la capa:** `pipeline/04_modelar.py` (ejecutado con `uv run python pipeline/04_modelar.py`)
**Origen:** únicamente el esquema `limpio`. Los esquemas `crudo` y `limpio` y la carpeta `Insumos/` no se modificaron.
**Métricas exactas de la corrida:** `reportes/_metricas_estrella.json` (generado por el mismo script).

Esta sección documenta el modelo estrella construido, su grano, la justificación de cada dimensión y las comprobaciones numéricas contra `limpio.items`. Se usa la bitácora —y no un cuarto informe— para no romper la regla de las tres pestañas de la aplicación.

---

## 1. Grano de la tabla de hechos

**`estrella.hechos_ventas` tiene una fila por cada fila de `limpio.items`: un producto dentro de un pedido.** La clave natural del grano es (`id_pedido`, `numero_item`); se comprobó que no existe ningún par duplicado.

- `limpio.items` ya venía a grano de ítem y conservó sus 112.650 filas en la etapa 2.
- La única unión de la tabla de hechos es con `limpio.pedidos` por `id_pedido`, que es 1:1 (99.441 claves distintas). Por eso el número de filas no cambia.
- **No se une `pagos`, `resenas` ni `productos` a la tabla de hechos.** Los atributos de pago y reseña viven en `dim_pedido`, ya agregados a grano de pedido en la etapa 2. Así ninguna unión puede multiplicar filas por los 2.961 pedidos con más de un pago ni por los 547 pedidos con más de una reseña.
- El resultado es exactamente **112.650 filas**, igual que `limpio.items`.

## 2. Tablas creadas y filas

Se reconstruyó el esquema `estrella` completo con 6 tablas: 5 dimensiones y 1 tabla de hechos. El grano de la tabla de hechos, la convención de `dia_semana`, la definición de `dias_entrega` y `entrega_tardia`, y la regla de `peso_gramos` quedan documentados dentro de la propia base con `COMMENT ON TABLE` y `COMMENT ON COLUMN`.

| Tabla | Grano | Filas | Clave |
|---|---|---:|---|
| `estrella.dim_cliente` | una fila por `id_cliente` | 99.441 | `id_cliente` |
| `estrella.dim_producto` | una fila por `id_producto` | 32.951 | `id_producto` |
| `estrella.dim_vendedor` | una fila por `id_vendedor` | 3.095 | `id_vendedor` |
| `estrella.dim_fecha` | una fila por día del calendario | 774 | `fecha` |
| `estrella.dim_pedido` | una fila por `id_pedido` | 99.441 | `id_pedido` |
| `estrella.hechos_ventas` | una fila por producto dentro de pedido | 112.650 | (`id_pedido`, `numero_item`) |
| **Total** | | **348.352** | |

### 2.1. `dim_cliente` — 99.441 filas

- Columnas: `id_cliente`, `id_cliente_unico`, `ciudad`, `estado`.
- Se toma completa de `limpio.clientes`, que ya es 1:1 por `id_cliente` (99.441 claves distintas, 0 nulas).
- `id_cliente_unico` se conserva porque `id_cliente` identifica la cuenta del pedido y no a la persona: 96.096 personas frente a 99.441 cuentas. Sin esta columna no se puede analizar recompra.
- `ciudad` y `estado` ya venían normalizados por la decisión 6 de la etapa 2.

### 2.2. `dim_producto` — 32.951 filas

- Columnas: `id_producto`, `categoria`, `categoria_ingles`, `peso_gramos`.
- Se toma de `limpio.productos`, que es 1:1 por `id_producto`.
- `peso_gramos` se convierte de texto a `INTEGER` con `TRY_CAST(NULLIF(trim(...), ''))`. Los **2** productos sin dimensiones en el origen quedan con `peso_gramos = NULL`; no se imputó ningún valor. Resultado: 32.949 productos con peso y 2 con `NULL`.
- La categoría se deja **desnormalizada** en esta dimensión (`categoria` y `categoria_ingles`), tal como pide la especificación de esta entrega: son 74 valores distintos y no se crea una tabla de categoría aparte. `categoria_ingles` conserva el nombre portugués en las 2 categorías sin traducción (`pc_gamer`, `portateis_cozinha_e_preparadores_de_alimentos`), sin inventar etiquetas.
- Los 610 productos con `categoria = 'sin_categoria'` se conservan; la dimensión mantiene las 32.951 filas.

### 2.3. `dim_vendedor` — 3.095 filas

- Columnas: `id_vendedor`, `ciudad`, `estado`.
- Se toma completa de `limpio.vendedores`, que es 1:1 por `id_vendedor` (0 nulos).
- Conserva la incidencia heredada de la etapa 2: 1 vendedor con `ciudad = '4482255'`. No se corrigió en esta etapa porque la decisión sigue pendiente del usuario; no afecta a ninguna clave ni a ningún conteo.

### 2.4. `dim_fecha` — 774 filas

- Columnas: `fecha` (`DATE`), `anio`, `trimestre`, `mes`, `dia`, `dia_semana`.
- Cubre **todos los días del calendario** entre la primera `fecha_compra` (`2016-09-04`) y la última (`2018-10-17`) de `limpio.pedidos`: 774 días consecutivos, sin huecos. Se genera con una serie diaria, no con las fechas observadas, para que un día sin ventas siga existiendo en el calendario.
- **`dia_semana` es el día de la semana ISO 8601: 1 = lunes, 2 = martes, 3 = miércoles, 4 = jueves, 5 = viernes, 6 = sábado, 7 = domingo.** Se calcula con `isodow(fecha)` de DuckDB y se verificó que todos los valores caen en el rango 1..7. Ejemplo de control: 2016-09-04 fue domingo y quedó con `dia_semana = 7`.
- La tabla de hechos usa `fecha_compra` como `DATE` (sin hora) y se une a esta dimensión por `fecha`. Se comprobó que las 112.650 fechas de hechos caen dentro del rango del calendario.

### 2.5. `dim_pedido` — 99.441 filas

- Columnas: `id_pedido`, `estado`, `tipo_pago_principal`, `total_pagado`, `n_pagos`, `calificacion`, `dias_entrega`, `entrega_tardia`, `fecha_inconsistente`.
- Tiene **todos** los pedidos: es un `LEFT JOIN` desde `limpio.pedidos` hacia `limpio.pagos` y `limpio.resenas`. Como ambas tablas ya están a una fila por pedido, los `LEFT JOIN` no multiplican filas.
- Reglas aplicadas:
  - `dias_entrega` = diferencia en días entre `fecha_compra` y `fecha_entrega`, comparando a nivel de fecha. Es `NULL` cuando no hay entrega: **2.965** pedidos, que coinciden exactamente con los pedidos sin `fecha_entrega` en `limpio.pedidos`. Rango observado: 0 a 210 días.
  - `entrega_tardia` = verdadero solo si hay entrega y la fecha de entrega es **posterior** a `fecha_estimada`; falso si no hay entrega. La comparación es por día, de modo que una entrega el mismo día estimado cuenta como a tiempo. Resultado: **6.535** entregas tardías y **0** pedidos sin entrega marcados como tardíos.
  - El pedido sin pago (`bfbd0f9bdef84302105ad712db648a6c`) queda con `total_pagado = 0,00`, `n_pagos = 0` y `tipo_pago_principal = NULL`.
  - Los **768** pedidos sin reseña quedan con `calificacion = NULL`.
  - `fecha_inconsistente` se arrastra de `limpio.pedidos` sin recalcular: **189** pedidos marcados, igual que en la etapa 2.
- Esta dimensión concentra los atributos de pago, reseña y entrega a grano de pedido, de modo que la tabla de hechos se mantiene estrictamente a grano de ítem.

### 2.6. `hechos_ventas` — 112.650 filas

- Columnas: `id_pedido`, `numero_item`, `id_cliente`, `id_producto`, `id_vendedor`, `fecha_compra` (`DATE`), `precio`, `flete`, `total`.
- `id_cliente` y `fecha_compra` se obtienen de `limpio.pedidos` mediante un `JOIN` por `id_pedido` que no multiplica filas (1:1).
- `total = precio + flete`, calculado en `DECIMAL(12,2)`. Se comprobó que las 112.650 filas cumplen `total = precio + flete` y que no hay precios ni fletes nulos.
- El grano se verificó explícitamente: **0** pares (`id_pedido`, `numero_item`) duplicados.

## 3. Comparación con `limpio.items`

| Concepto | `limpio.items` | `estrella.hechos_ventas` | Diferencia |
|---|---:|---:|---:|
| Filas | 112.650 | 112.650 | **0** |
| Suma de `precio` | 13.591.643,70 | 13.591.643,70 | **0,00** |
| Suma de `flete` | 2.256.599,44 | 2.256.599,44 | **0,00** |
| Suma de `total` | — | 15.848.243,14 | — |

La suma de `total` de la tabla de hechos (15.848.243,14) es exactamente `precio + flete` de los 112.650 ítems. No se perdió ni se duplicó ningún ítem ni ningún centavo.

## 4. Integridad referencial: filas huérfanas

Cada fila de `hechos_ventas` se comprobó contra las 5 dimensiones con `NOT EXISTS`:

| Dimensión | Filas de hechos sin correspondencia |
|---|---:|
| Cliente (`dim_cliente.id_cliente`) | **0** |
| Producto (`dim_producto.id_producto`) | **0** |
| Vendedor (`dim_vendedor.id_vendedor`) | **0** |
| Fecha (`dim_fecha.fecha`) | **0** |
| Pedido (`dim_pedido.id_pedido`) | **0** |

## 5. Unicidad de las claves de dimensión

| Dimensión | Clave | Filas | Claves distintas | Duplicadas | Nulas |
|---|---|---:|---:|---:|---:|
| `dim_cliente` | `id_cliente` | 99.441 | 99.441 | 0 | 0 |
| `dim_producto` | `id_producto` | 32.951 | 32.951 | 0 | 0 |
| `dim_vendedor` | `id_vendedor` | 3.095 | 3.095 | 0 | 0 |
| `dim_fecha` | `fecha` | 774 | 774 | 0 | 0 |
| `dim_pedido` | `id_pedido` | 99.441 | 99.441 | 0 | 0 |

Ninguna dimensión tiene claves duplicadas ni nulas: una fila por clave.

## 6. Solo se leyó `limpio` y no se modificó nada

- Todas las sentencias del script leen exclusivamente de `limpio.*`. El script audita su propio SQL y **falla si alguna sentencia menciona `crudo.`**; la comprobación pasó.
- Antes y después de construir la estrella se tomó la huella (filas y número de columnas) de las 8 tablas de `crudo` y de las 8 tablas de `limpio`: **idéntica en ambos momentos**. Ningún esquema distinto de `estrella` cambió.
- El esquema `estrella` se reconstruye dentro de una transacción: se elimina y se vuelve a crear, y cada tabla se crea con `CREATE OR REPLACE TABLE`. Si algo falla, la base conserva la versión anterior.
- No se borró ninguna fila en esta etapa: la estrella solo agrega y reorganiza lo que ya estaba en `limpio`.
- No se abrió `Insumos/` para escritura y no se usó `pip`; la ejecución fue con `uv run`.
- Re-ejecución: `pipeline/04_modelar.py` se ejecutó **dos veces seguidas** con `uv run python pipeline/04_modelar.py`. Ambas corridas terminaron sin error, con los mismos 348.352 registros en `estrella`, y `reportes/_metricas_estrella.json` quedó idéntico byte a byte (mismo SHA-256).

## 7. Incidencias

1. **2 productos con `peso_gramos = NULL`.** Son los mismos 2 productos sin dimensiones de la etapa 2; la conversión de texto a entero deja la celda vacía como `NULL` en lugar de imputar 0. Queda documentado y no afecta a ninguna clave.
2. **1 pedido con `total_pagado = 0,00` y `tipo_pago_principal = NULL`.** Es el único pedido sin pago del dataset; se conserva para no perder el pedido en `dim_pedido`.
3. **6.535 entregas tardías.** Se cuentan comparando la fecha de entrega con la fecha estimada a nivel de día. Este número es una medición del modelo, no una regla de validación; la tolerancia y el umbral son competencia del validador en su pasada B.
4. **No se creó una dimensión de categoría.** La especificación de esta entrega fija exactamente 5 dimensiones; `categoria` y `categoria_ingles` quedan desnormalizadas en `dim_producto`. El plan de trabajo mencionaba una dimensión de categoría, pero esta entrega la sustituye por la desnormalización.
