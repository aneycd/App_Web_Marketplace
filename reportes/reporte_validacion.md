# Reporte de validación — capa limpia (pasada A)

**Proyecto:** pipeline de datos Olist  
**Fecha:** 2026-12-02  
**Etapa:** 3 de 7 — validador, pasada A  
**Alcance:** únicamente el esquema `limpio` de `olist.duckdb`.  
Las reglas 1 a 4 contrastan `limpio` contra el esquema `crudo` de solo lectura. El esquema `estrella` no forma parte de esta pasada.  
**Base de datos:** `olist.duckdb`, abierta en modo solo lectura.  
**Script que reproduce este informe:** `pipeline/03_validar.py`  
**Ejecución:** `uv run python pipeline/03_validar.py`  
**Corrida que generó este archivo:** 2026-12-02 20:36:31  

---

## 1. Resumen de las 8 reglas

Reglas aprobadas: **8 de 8**. Reglas incumplidas: **0**.

| # | Regla | Resultado | Cifra que lo demuestra |
|---|---|---|---|
| 1 | Filas y unicidad de `limpio.pedidos` | **APROBADA** | crudo 99.441 / limpio 99.441 filas; 99.441 claves distintas; 0 claves repetidas; 0 nulos |
| 2 | Filas de `limpio.items` | **APROBADA** | crudo 112.650 / limpio 112.650 filas |
| 3 | Sumas de precio y flete de `items` | **APROBADA** | precio 13.591.643,70 = 13.591.643,70; flete 2.256.599,44 = 2.256.599,44 |
| 4 | Suma de pagos de `pagos` | **APROBADA** | pagos 16.008.872,12 = 16.008.872,12 |
| 5 | Unicidad de `id_pedido` en `resenas` y `pagos` | **APROBADA** | `resenas` 98.673 filas / 0 repetidos; `pagos` 99.440 filas / 0 repetidos |
| 6 | Rangos de `calificacion`, `precio` y `flete` | **APROBADA** | 0 calificaciones fuera de rango; 0 items con monto negativo o nulo |
| 7 | Coherencia temporal de la entrega | **APROBADA** | 0 pedidos con entrega anterior a la compra |
| 8 | Integridad referencial de `items` | **APROBADA** | 0 items sin pedido, 0 sin producto, 0 sin vendedor |

---

## 2. Detalle por regla

### Regla 1 — Filas y unicidad de `limpio.pedidos`

**Definición:** `count(*)` de `limpio.pedidos` igual a `count(*)` de `crudo.pedidos`; `count(distinct id_pedido)` igual al número de filas; `count(*)` de `id_pedido` nulos igual a 0.

**Cifras:**
- Filas en `crudo.pedidos`: **99.441**.
- Filas en `limpio.pedidos`: **99.441**.
- Valores distintos de `id_pedido`: **99.441**.
- Claves `id_pedido` repetidas: **0**.
- Valores nulos en `id_pedido`: **0**.

**Resultado: APROBADA.**

### Regla 2 — Filas de `limpio.items`

**Definición:** `count(*)` de `limpio.items` igual a `count(*)` de `crudo.items`.

**Cifras:**
- Filas en `crudo.items`: **112.650**.
- Filas en `limpio.items`: **112.650**.
- Diferencia: **0** filas.

**Resultado: APROBADA.**

### Regla 3 — Sumas de precio y flete de `items`

**Definición:** `sum(cast(price as decimal(18,2)))` y `sum(cast(freight_value as decimal(18,2)))` de `crudo.items` comparados con `sum(precio)` y `sum(flete)` de `limpio.items`, con igualdad exacta.

**Cifras:**
- Suma de `precio` — crudo: **13.591.643,70** / limpio: **13.591.643,70** / diferencia: **0,00**.
- Suma de `flete` — crudo: **2.256.599,44** / limpio: **2.256.599,44** / diferencia: **0,00**.

**Resultado: APROBADA.**

### Regla 4 — Suma de pagos de `pagos`

**Definición:** `sum(cast(payment_value as decimal(18,2)))` de `crudo.pagos` comparada con `sum(total_pagado)` de `limpio.pagos`, con igualdad exacta.

**Cifras:**
- Suma de pagos — crudo: **16.008.872,12** / limpio: **16.008.872,12** / diferencia: **0,00**.

**Resultado: APROBADA.**

### Regla 5 — Unicidad de `id_pedido` en `resenas` y `pagos`

**Definición:** `count(*)` de grupos `id_pedido` con más de una fila en `limpio.resenas` igual a 0 y lo mismo en `limpio.pagos`.

**Cifras:**
- `limpio.resenas`: **98.673** filas, **0** `id_pedido` repetidos.
- `limpio.pagos`: **99.440** filas, **0** `id_pedido` repetidos.

**Resultado: APROBADA.**

### Regla 6 — Rangos de `calificacion`, `precio` y `flete`

**Definición:** `calificacion` entre 1 y 5 en `limpio.resenas`; `precio` y `flete` no negativos en `limpio.items`. Se cuentan las filas que incumplen.

**Cifras:**
- Reseñas con `calificacion` nula o fuera de 1..5: **0**.
- Distribución de `calificacion`: 1 → 11.363; 2 → 3.131; 3 → 8.133; 4 → 19.038; 5 → 57.008.
- Items con `precio` o `flete` nulo o negativo: **0**.
- Mínimos observados: `precio` = **0,85**, `flete` = **0,00**.

**Resultado: APROBADA.**

### Regla 7 — Coherencia temporal de la entrega

**Definición:** `count(*)` de filas de `limpio.pedidos` con `fecha_entrega < fecha_compra` igual a 0. Las entregas nulas no cuentan.

**Cifras:**
- Pedidos con `fecha_entrega < fecha_compra`: **0**.
- Pedidos con `fecha_entrega` no nula (universo comparado): **96.476** de 99.441.
- Pedidos con `fecha_compra` nula: **0**.
- Los pedidos sin `fecha_entrega` no se cuentan como incumplimiento: la ausencia de entrega es un hecho de negocio, no una fecha incoherente.

**Resultado: APROBADA.**

### Regla 8 — Integridad referencial de `items`

**Definición:** `left join` de `limpio.items` contra `limpio.pedidos` (`id_pedido`), `limpio.productos` (`id_producto`) y `limpio.vendedores` (`id_vendedor`); se cuentan los items que no encuentran ninguna de las tres claves.

**Cifras:**
- Items sin pedido en `limpio.pedidos`: **0**.
- Items sin producto en `limpio.productos`: **0**.
- Items sin vendedor en `limpio.vendedores`: **0**.
- Items con al menos una clave sin resolver: **0** de 112.650.

**Resultado: APROBADA.**

---

## 3. Las tres sumas de control (reglas 3 y 4)

| Concepto | Suma en `crudo` | Suma en `limpio` | Diferencia |
|---|---:|---:|---:|
| Suma de precio (`price` / `precio`) | 13.591.643,70 | 13.591.643,70 | 0,00 |
| Suma de flete (`freight_value` / `flete`) | 2.256.599,44 | 2.256.599,44 | 0,00 |
| Suma de pagos (`payment_value` / `total_pagado`) | 16.008.872,12 | 16.008.872,12 | 0,00 |

Las comparaciones se hacen con `DECIMAL(18,2)` y `=` exacto: no se aplica redondeo ni tolerancia en estas tres sumas globales.

---

## 4. Ejemplos de reglas incumplidas

Ninguna regla quedó incumplida, por lo que no hay filas de ejemplo que mostrar. Los bloques de 5 ejemplos se emiten automáticamente cuando una regla falla.

---

## 5. Confirmación de no modificación

- La conexión se abrió con `duckdb.connect(..., read_only=True)`; el motor rechaza cualquier `CREATE`, `INSERT`, `UPDATE`, `DELETE` o `ALTER` sobre esta base.
- El script no contiene ninguna sentencia de escritura: solo ejecuta `SELECT` y consultas de metadatos en `information_schema`.
- Se tomó una huella (filas y columnas) de las 8 tablas de `crudo` y las 8 de `limpio` al inicio y al final de la corrida. Las dos huellas son idénticas: **confirmado**.

Huella final de la corrida:

| Tabla | Filas | Columnas |
|---|---:|---:|
| `crudo.pedidos` | 99.441 | 8 |
| `crudo.clientes` | 99.441 | 5 |
| `crudo.items` | 112.650 | 7 |
| `crudo.pagos` | 103.886 | 5 |
| `crudo.resenas` | 99.224 | 7 |
| `crudo.productos` | 32.951 | 9 |
| `crudo.vendedores` | 3.095 | 4 |
| `crudo.traduccion` | 71 | 2 |
| `limpio.pedidos` | 99.441 | 9 |
| `limpio.clientes` | 99.441 | 5 |
| `limpio.items` | 112.650 | 7 |
| `limpio.pagos` | 99.440 | 4 |
| `limpio.resenas` | 98.673 | 3 |
| `limpio.productos` | 32.951 | 10 |
| `limpio.vendedores` | 3.095 | 4 |
| `limpio.traduccion` | 71 | 2 |

- No se corrigió ningún dato: los valores se leyeron tal como están en la base. Este script no imputa, normaliza ni descarta filas.
- No se modificó ningún archivo de `Insumos/`.

---

## 6. Veredicto sobre la capa `limpio`

**La capa `limpio` HABILITA al modelador.** Las 8 reglas de la pasada A quedaron aprobadas: los pedidos y los items conservan sus filas, las claves de pedido son únicas en `pedidos`, `pagos` y `resenas`, las sumas de precio, flete y pagos coinciden al centavo con `crudo`, no hay calificaciones fuera de rango ni montos negativos, no hay entregas anteriores a la compra y todo item encuentra su pedido, producto y vendedor. La etapa 4 puede construirse leyendo solo `limpio`.

---

## 7. Observaciones fuera de alcance

- La incidencia abierta en la bitácora de la etapa 2 sigue presente: 1 vendedor (`ceb7b4fb9401cd378de7886317ad1b47`, estado `RJ`) tiene `ciudad = '4482255'`, un valor puramente numérico heredado del origen. No incumple ninguna de las 8 reglas de esta pasada: no altera conteos, claves, montos ni integridad referencial. Queda para decisión del usuario y no impide construir la etapa 4.
- La capa `estrella` no se evalúa en esta pasada; sus reglas de grano, conteo e integridad corresponden a la pasada B.

---

*Informe generado automáticamente por `pipeline/03_validar.py`. Cada regla termina en APROBADA o en su contrario, con la cifra exacta que lo demuestra.*
