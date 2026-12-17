# Inventario de datos — esquema `crudo`

**Proyecto:** pipeline de datos Olist
**Etapa:** 1 de 7 — perfilador
**Fecha:** 2026-12-02
**Base de datos:** `olist.duckdb` (esquemas `crudo`, `limpio`, `estrella`)
**Script que carga y mide:** `pipeline/01_perfilar.py` (ejecutado con `uv run`)

Este documento describe lo que hay en los 8 CSV de `Insumos/` **tal como llegan**. No se corrigió, normalizó ni eliminó ningún dato. Las 8 tablas del esquema `crudo` tienen todas sus columnas de tipo `VARCHAR` (texto) y conservan todas las filas de origen.

---

## 0. Definiciones usadas

| Término | Definición operativa en este informe |
|---|---|
| **Vacío** | Celda con `NULL` o con cadena vacía o solo espacios. La carga conserva las celdas vacías como `''` (no las convierte a `NULL`); por eso la medición cuenta ambas formas. |
| **Filas** | Registros lógicos leídos por un parser CSV real (no líneas físicas del archivo: hay saltos de línea dentro de comentarios de reseñas). |
| **Clave del grano** | Columna o columnas que identifican un registro según el grano declarado por la fuente. |
| **Clave repetida** | Valor de la clave del grano que aparece en más de una fila. |
| **Pedido** | Valor distinto de `order_id` en `crudo.pedidos`. |
| **Fecha de despacho** | `order_delivered_carrier_date` (entrega al transportista). |
| **Fecha de entrega** | `order_delivered_customer_date` (entrega al cliente). |
| **Ciudad mal escrita** | `seller_city` que contiene `/`, `,` o algún dígito. Es un criterio sintáctico, no una validación contra una lista oficial de municipios. |
| **Categoría sin traducción** | `product_category_name` no vacío de `crudo.productos` que no existe en `crudo.traduccion.product_category_name`. |
| **Cliente único** | Valor distinto de `customer_unique_id` (persona), frente a `customer_id` (una fila por pedido en la fuente). |
| **Monto** | Valor leído como número solo para medir rangos y sumas; en `crudo` sigue almacenado como texto. |

---

## 1. Tabla resumen del esquema `crudo`

| Tabla cruda | Archivo de origen | Filas | Columnas |
|---|---|---:|---:|
| `crudo.pedidos` | `olist_orders_dataset.csv` | 99.441 | 8 |
| `crudo.clientes` | `olist_customers_dataset (2).csv` | 99.441 | 5 |
| `crudo.items` | `olist_order_items_dataset.csv` | 112.650 | 7 |
| `crudo.pagos` | `olist_order_payments_dataset.csv` | 103.886 | 5 |
| `crudo.resenas` | `olist_order_reviews_dataset.csv` | 99.224 | 7 |
| `crudo.productos` | `olist_products_dataset.csv` | 32.951 | 9 |
| `crudo.vendedores` | `olist_sellers_dataset.csv` | 3.095 | 4 |
| `crudo.traduccion` | `product_category_name_translation.csv` | 71 | 2 |
| **Total** | 8 archivos | **550.759** | **47** |

Los 8 conteos coinciden exactamente con los esperados en `AGENTS.md`. Todas las columnas son `VARCHAR`; no falta ninguna columna del CSV y no hay nombres duplicados. El BOM del archivo de traducción y los saltos CRLF quedaron absorbidos por el parser (0 residuos de BOM en nombres de columna y 0 residuos de `CR` en valores).

---

## 2. Detalle por tabla

### 2.1. `crudo.pedidos` — grano: un pedido

- **Clave:** `order_id`. **Claves distintas:** 99.441. **Claves repetidas:** 0. **Filas en claves repetidas:** 0.
- **Columnas (8):** `order_id`, `customer_id`, `order_status`, `order_purchase_timestamp`, `order_approved_at`, `order_delivered_carrier_date`, `order_delivered_customer_date`, `order_estimated_delivery_date`.

| Columna | Vacíos |
|---|---:|
| `order_id` | 0 |
| `customer_id` | 0 |
| `order_status` | 0 |
| `order_purchase_timestamp` | 0 |
| `order_approved_at` | 160 |
| `order_delivered_carrier_date` | 1.783 |
| `order_delivered_customer_date` | 2.965 |
| `order_estimated_delivery_date` | 0 |

Rangos de fechas (texto `YYYY-MM-DD HH:MM:SS`, sin zona horaria; 0 valores ilegibles):

| Columna | Mínimo | Máximo |
|---|---|---|
| `order_purchase_timestamp` | 2016-09-04 21:15:19 | 2018-10-17 17:30:18 |
| `order_approved_at` | 2016-09-15 12:16:38 | 2018-09-03 17:40:06 |
| `order_delivered_carrier_date` | 2016-10-08 10:34:01 | 2018-09-11 19:48:28 |
| `order_delivered_customer_date` | 2016-10-11 13:46:32 | 2018-10-17 13:22:46 |
| `order_estimated_delivery_date` | 2016-09-30 00:00:00 | 2018-11-12 00:00:00 |

Distribución de `order_status`: `delivered` 96.478; `shipped` 1.107; `canceled` 625; `unavailable` 609; `invoiced` 314; `processing` 301; `created` 5; `approved` 2.

### 2.2. `crudo.clientes` — grano: un `customer_id`

- **Clave:** `customer_id`. **Claves distintas:** 99.441. **Claves repetidas:** 0. **Filas en claves repetidas:** 0.
- **Columnas (5):** `customer_id`, `customer_unique_id`, `customer_zip_code_prefix`, `customer_city`, `customer_state`.
- **Vacíos:** 0 en las 5 columnas.

### 2.3. `crudo.items` — grano: un ítem de pedido

- **Clave:** (`order_id`, `order_item_id`). **Claves distintas:** 112.650. **Claves repetidas:** 0. **Filas en claves repetidas:** 0.
- **Columnas (7):** `order_id`, `order_item_id`, `product_id`, `seller_id`, `shipping_limit_date`, `price`, `freight_value`.
- **Vacíos:** 0 en las 7 columnas.
- **Pedidos distintos representados:** 98.666. **Pedidos con más de un ítem:** 9.803. **Máximo de ítems por pedido:** 21 (`order_item_id` va de 1 a 21).
- `shipping_limit_date`: 2016-09-19 00:15:34 → 2020-04-09 22:35:08 (0 ilegibles).
- `price`: mínimo 0,85; máximo 6.735,00; suma 13.591.643,70 BRL (0 ilegibles).
- `freight_value`: mínimo 0,00; máximo 409,68; suma 2.256.599,44 BRL (0 ilegibles). Hay 383 ítems con flete 0,00; ningún ítem con precio 0,00.

### 2.4. `crudo.pagos` — grano: un pago

- **Clave:** (`order_id`, `payment_sequential`). **Claves distintas:** 103.886. **Claves repetidas:** 0. **Filas en claves repetidas:** 0.
- **Columnas (5):** `order_id`, `payment_sequential`, `payment_type`, `payment_installments`, `payment_value`.
- **Vacíos:** 0 en las 5 columnas.
- **Pedidos distintos representados:** 99.440. **Pedidos con más de un pago:** 2.961. **Máximo de pagos por pedido:** 29.
- `payment_value`: mínimo 0,00; máximo 13.664,08; suma 16.008.872,12 BRL (0 ilegibles). Hay 9 pagos con valor 0,00.
- `payment_type`: `credit_card` 76.795; `boleto` 19.784; `voucher` 5.775; `debit_card` 1.529; `not_defined` 3.
- `payment_installments`: entre 0 y 24 (existe el valor 0).

### 2.5. `crudo.resenas` — grano declarado: una reseña

- **Clave:** `review_id`. **Claves distintas:** 98.410. **Claves repetidas:** 789. **Filas en claves repetidas:** 1.603.
- **Columnas (7):** `review_id`, `order_id`, `review_score`, `review_comment_title`, `review_comment_message`, `review_creation_date`, `review_answer_timestamp`.

| Columna | Vacíos |
|---|---:|
| `review_id` | 0 |
| `order_id` | 0 |
| `review_score` | 0 |
| `review_comment_title` | 87.658 |
| `review_comment_message` | 58.256 |
| `review_creation_date` | 0 |
| `review_answer_timestamp` | 0 |

- `review_creation_date`: 2016-10-02 00:00:00 → 2018-08-31 00:00:00.
- `review_answer_timestamp`: 2016-10-07 18:32:28 → 2018-10-29 12:27:35.
- `review_score`: 1 → 11.424; 2 → 3.151; 3 → 8.179; 4 → 19.142; 5 → 57.328.
- **Pedidos distintos representados:** 98.673. **Pedidos con más de una reseña:** 547. **Máximo de reseñas por pedido:** 3.
- **Nota de grano:** `review_id` **no** es clave única; el grano real es (al menos) un registro por reseña y pedido. Los 789 identificadores repetidos aparecen siempre en pedidos distintos: 0 identificadores se repiten dentro del mismo pedido.

### 2.6. `crudo.productos` — grano: un producto

- **Clave:** `product_id`. **Claves distintas:** 32.951. **Claves repetidas:** 0. **Filas en claves repetidas:** 0.
- **Columnas (9):** `product_id`, `product_category_name`, `product_name_lenght`, `product_description_lenght`, `product_photos_qty`, `product_weight_g`, `product_length_cm`, `product_height_cm`, `product_width_cm`.

| Columna | Vacíos |
|---|---:|
| `product_id` | 0 |
| `product_category_name` | 610 |
| `product_name_lenght` | 610 |
| `product_description_lenght` | 610 |
| `product_photos_qty` | 610 |
| `product_weight_g` | 2 |
| `product_length_cm` | 2 |
| `product_height_cm` | 2 |
| `product_width_cm` | 2 |

`product_name_lenght` y `product_description_lenght` están mal escritas en el origen (dicen `lenght` en lugar de `length`). Se conservan tal cual.

### 2.7. `crudo.vendedores` — grano: un vendedor

- **Clave:** `seller_id`. **Claves distintas:** 3.095. **Claves repetidas:** 0. **Filas en claves repetidas:** 0.
- **Columnas (4):** `seller_id`, `seller_zip_code_prefix`, `seller_city`, `seller_state`.
- **Vacíos:** 0 en las 4 columnas.
- 3.095 vendedores repartidos en 611 valores distintos de `seller_city`.

### 2.8. `crudo.traduccion` — grano: una categoría

- **Clave:** `product_category_name`. **Claves distintas:** 71. **Claves repetidas:** 0. **Filas en claves repetidas:** 0.
- **Columnas (2):** `product_category_name`, `product_category_name_english`.
- **Vacíos:** 0 en ambas columnas.
- Las 71 categorías de la traducción tienen al menos un producto asociado (0 traducciones sin uso).

---

## 3. Hallazgos de calidad (numerados, sin corregir)

### Hallazgo 1 — Productos sin categoría: **610 productos**

610 de 32.951 filas de `crudo.productos` tienen `product_category_name` vacío. Son exactamente los mismos 610 productos que además tienen vacíos `product_name_lenght`, `product_description_lenght` y `product_photos_qty`. No se eliminaron.

### Hallazgo 2 — `review_id` repetido y pedidos con más de una reseña

- **789 `review_id` distintos** aparecen más de una vez.
- Esas repeticiones involucran **1.603 filas** de las 99.224 (el 100 % de las filas de esos identificadores; no hay filas del mismo `review_id` en un solo pedido: los 789 identificadores repetidos siempre cruzan pedidos distintos).
- **547 pedidos** tienen más de una reseña (máximo 3 reseñas en un pedido).
- Los `review_id` reutilizados aparecen en **1.412 pedidos** distintos (los 1.603 registros con `review_id` repetido se reparten en esos pedidos).
- Consecuencia: unir `resenas` a `pedidos` por `order_id` multiplica filas en esos 547 pedidos; unir por `review_id` es incorrecto porque ese identificador no es único.

### Hallazgo 3 — Pedidos sin ningún producto en `items`: **775 pedidos**

De los 99.441 pedidos, 775 no tienen ninguna fila en `crudo.items`. Por estado: `unavailable` 603, `canceled` 164, `created` 5, `invoiced` 2, `shipped` 1. Los 775 sí tienen al menos un pago registrado. `items` cubre 98.666 pedidos distintos.

### Hallazgo 4 — Pedidos sin ningún pago: **1 pedido**

Un único pedido no tiene fila en `crudo.pagos`: `bfbd0f9bdef84302105ad712db648a6c`, con estado `delivered`. `pagos` cubre 99.440 pedidos distintos de 99.441.

### Hallazgo 5 — Categorías de producto sin traducción: **2 categorías**

Las 73 categorías distintas no vacías de `crudo.productos` se comparan contra las 71 de `crudo.traduccion`. Faltan exactamente:

1. `pc_gamer` — 3 productos.
2. `portateis_cozinha_e_preparadores_de_alimentos` — 10 productos.

No se inventó traducción para ellas.

### Hallazgo 6 — Fechas incoherentes

| Caso | Definición | Pedidos |
|---|---|---:|
| Despacho anterior a la compra | `order_delivered_carrier_date` < `order_purchase_timestamp`, ambas no vacías | **166** |
| Entrega anterior al despacho | `order_delivered_customer_date` < `order_delivered_carrier_date`, ambas no vacías | **23** |
| **Total de pedidos afectados** | unión de ambos casos | **189** |

Los dos casos no se solapan (0 pedidos cumplen ambos; 166 + 23 = 189). Por estado, los 166 de despacho son `delivered` 165 y `shipped` 1; los 23 de entrega son todos `delivered`. Como control adicional: 0 pedidos tienen aprobación anterior a la compra, 0 tienen entrega anterior a la compra y 0 tienen fecha estimada anterior a la compra.

### Hallazgo 7 — Ciudades de vendedores mal escritas: **18 vendedores**

18 filas de `crudo.vendedores` tienen `seller_city` con `/`, `,` o dígitos. Cada valor aparece en un solo vendedor. Diez ejemplos con el valor exacto:

| # | `seller_city` exacto | Vendedores |
|---:|---|---:|
| 1 | `4482255` | 1 |
| 2 | `auriflama/sp` | 1 |
| 3 | `barbacena/ minas gerais` | 1 |
| 4 | `carapicuiba / sao paulo` | 1 |
| 5 | `cariacica / es` | 1 |
| 6 | `jacarei / sao paulo` | 1 |
| 7 | `maua/sao paulo` | 1 |
| 8 | `mogi das cruzes / sp` | 1 |
| 9 | `novo hamburgo, rio grande do sul, brasil` | 1 |
| 10 | `pinhais/pr` | 1 |

Los 8 valores restantes del mismo criterio son: `ribeirao preto / sao paulo`, `rio de janeiro / rio de janeiro`, `rio de janeiro, rio de janeiro, brasil`, `santo andre/sao paulo`, `sao paulo / sao paulo`, `sao sebastiao da grama/sp`, `sbc/sp`, `sp / sp`.

### Hallazgo 8 — Clientes únicos frente a `customer_id`

- **`customer_id` distintos: 99.441** (uno por fila; es la clave de la tabla y coincide 1:1 con pedidos).
- **`customer_unique_id` distintos: 96.096** (personas).
- **2.997 personas** tienen más de un `customer_id`.
- `pedidos.customer_id` resuelve siempre en `clientes` (0 pedidos sin cliente) y todos los clientes tienen al menos un pedido (0 clientes sin pedido).

Para analizar recurrencia hay que usar `customer_unique_id`, no `customer_id`.

### Hallazgo 9 — Pedidos sin reseña: **768 pedidos**

768 pedidos no tienen ninguna fila en `crudo.resenas` (99.441 − 98.673 pedidos cubiertos). No se eliminaron ni se imputaron.

### Hallazgo 10 — Productos sin dimensiones: **2 productos**

2 productos tienen vacíos `product_weight_g`, `product_length_cm`, `product_height_cm` y `product_width_cm`. Son distintos de los 610 productos sin categoría (que sí tienen dimensiones).

---

## 4. Claves, grano y uniones que multiplican filas

| Tabla | Clave del grano | Filas por pedido | Riesgo de unión |
|---|---|---|---|
| `pedidos` | `order_id` | 1 | Ninguno por `order_id`. |
| `clientes` | `customer_id` | 1 (1:1 con pedidos) | Ninguno por `customer_id`; usar `customer_unique_id` para personas. |
| `items` | (`order_id`, `order_item_id`) | hasta 21 | **Multiplica** al unir con pagos o reseñas sin agregar antes. |
| `pagos` | (`order_id`, `payment_sequential`) | hasta 29 | **Multiplica** al unir con ítems o reseñas. |
| `resenas` | (`review_id`) no única; grano real por pedido/reseña | hasta 3 | **Multiplica**; además `review_id` se reutiliza entre pedidos. Unir por `order_id` y agregar a grano de pedido. |
| `productos` | `product_id` | — | 1:1 por `product_id`. |
| `vendedores` | `seller_id` | — | 1:1 por `seller_id`. |
| `traduccion` | `product_category_name` | — | 1:1 por categoría; 2 categorías no traducen. |

Regla práctica para las etapas siguientes: **agregar `items`, `pagos` y `resenas` a grano de pedido antes de unirlas entre sí**. En `items` el grano es producto dentro de pedido y es la base natural de la tabla de hechos.

---

## 5. Rarezas de formato detectadas en el origen

- Encabezados entre comillas en `olist_orders_dataset.csv`, `olist_order_reviews_dataset.csv` y `olist_products_dataset.csv`.
- Fin de línea CRLF en `olist_order_reviews_dataset.csv` y `product_category_name_translation.csv`.
- BOM UTF-8 al inicio de `product_category_name_translation.csv`.
- Saltos de línea dentro de `review_comment_message`, por lo que el número de líneas físicas no coincide con el de registros.
- Nombres de columna mal escritos en `productos`: `product_name_lenght` y `product_description_lenght`.

Nada de esto se corrigió en `crudo`: el parser lo absorbió y los valores se conservan como texto.

---

## 6. Decisiones técnicas de la carga (para trazabilidad)

1. `Insumos/` se abrió en modo solo lectura; no se movió, renombró ni reescribió ningún CSV.
2. Cada CSV se leyó con `pandas.read_csv(dtype=str, keep_default_na=False, encoding="utf-8-sig")`: todas las columnas como texto, celdas vacías conservadas como `''` y BOM eliminado si existe.
3. Cada tabla se creó con `CREATE OR REPLACE TABLE` dentro de `crudo`, y los esquemas se crean con `IF NOT EXISTS`. El script se ejecutó dos veces seguidas con resultados idénticos.
4. Se verificó por metadatos que las 47 columnas de `crudo` son `VARCHAR`; el script falla si encuentra una columna no textual.
5. No se aplicó ninguna conversión de tipos, limpieza, deduplicación ni descarte de filas. Las fechas y los montos solo se convierten de forma temporal (`TRY_CAST`) para medir rangos.
6. Las métricas exactas de esta corrida quedan en `reportes/_metricas_perfil.json`, generado por el mismo script, para auditoría.

---

## 7. Observación adicional: pago frente a ítems + flete

Comparación exacta al centavo por pedido, sumando `price` + `freight_value` de `items` y `payment_value` de `pagos`, ambos agregados a grano de pedido: **639 pedidos** tienen diferencia distinta de cero (366 con diferencia mayor a 0,01 BRL; 318 con diferencia mayor a 0,50 BRL; máximo 336,93 BRL). Hay 98.665 pedidos con ítems y pagos, 775 solo con pago y 1 solo con ítems.

La cifra de referencia de 441 que aparece en `AGENTS.md` no se reproduce con esta definición exacta al centavo. No se adopta ninguna tolerancia en esta etapa: la comparación queda medida y la decisión de tolerancia corresponde al validador. No se corrigió ningún monto.

---

## 8. Lo que esta etapa NO hizo

- No eliminó filas.
- No imputó valores.
- No tradujo categorías.
- No normalizó ciudades, fechas ni montos.
- No deduplicó reseñas.
- No escribió en `limpio` ni en `estrella` (solo creó los esquemas vacíos).
- No modificó ningún archivo de `Insumos/`.
