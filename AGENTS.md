# AGENTS.md

## Idioma

- Responde siempre en español, salvo que el usuario pida explícitamente otro idioma. Mantén en su idioma original nombres de archivos, columnas, código, comandos y mensajes de error.

## Repo shape

- Data-only workspace: `Insumos/` contains the Olist Brazilian e-commerce dataset. There is no application code, build, test suite, or manifest to discover.
- Treat the CSVs as immutable source data; create new scripts/output directories rather than editing `Insumos/`.
- Python 3.12 + pandas 3.0.6 are available globally. No virtualenv or project config exists.

## Tables (verified)

| File | Grain | Rows |
|---|---|---|
| `olist_orders_dataset.csv` | one order | 99,441 |
| `olist_customers_dataset (2).csv` | one `customer_id` | 99,441 |
| `olist_order_items_dataset.csv` | one order item | 112,650 (98,666 orders) |
| `olist_order_payments_dataset.csv` | one payment | 103,886 (99,440 orders) |
| `olist_order_reviews_dataset.csv` | one review | 99,224 (98,673 orders) |
| `olist_products_dataset.csv` | one product | 32,951 |
| `olist_sellers_dataset.csv` | one seller | 3,095 |
| `product_category_name_translation.csv` | category mapping | 71 |

Note the customers filename includes `" (2)"`. Use it verbatim.

## Joins and fan-out

- `orders.customer_id` is 1:1 with customers. For repeat-customer analysis use `customer_unique_id` (96,096 unique people; 2,997 repeat).
- `order_items`, `order_payments`, and `order_reviews` are 1:N against orders. Aggregate to order grain first, or revenue/count metrics inflate (2,961 orders have multiple payments, 547 have multiple reviews, up to 21 items per order).
- Join reviews on `order_id`, **not** `review_id`: 789 review IDs are reused across different orders.
- Product categories are in Portuguese; map with `product_category_name_translation.csv`. `pc_gamer` and `portateis_cozinha_e_preparadores_de_alimentos` have no translation.
- All item `product_id`/`seller_id` values resolve. 775 orders have no items (mostly `unavailable`/`canceled`), 1 order has no payment, 768 have no review.

## Data quirks

- Timestamps are naive `YYYY-MM-DD HH:MM:SS` strings. Parse explicitly (e.g. `parse_dates=`); there is no timezone info. Null approval/delivery timestamps are meaningful (canceled or undelivered), not dirty data.
- Purchase dates span 2016-09-04 to 2018-10-17, but the final months are sparse; avoid extrapolating time trends from the tail.
- `product_name_lenght` and `product_description_lenght` are misspelled in the source. Keep the exact column names.
- 610 products have null category/name/description-length fields; 2 products lack dimensions. Don't drop these rows implicitly.
- CSV formatting is inconsistent: quoted headers in orders/reviews/products, CRLF in reviews and translation, UTF-8 BOM in translation, and embedded newlines in review comments. Always use a real CSV parser; raw line counts do not equal record counts.
- Item `price` + `freight_value` matches summed `payment_value` for all but 441 orders. Don't assume payment reconciliation.
- Monetary values are BRL.

## Quick start

```python
import pandas as pd

orders = pd.read_csv(
    "Insumos/olist_orders_dataset.csv",
    parse_dates=[
        "order_purchase_timestamp", "order_approved_at",
        "order_delivered_carrier_date", "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ],
)
```

## Reglas del proyecto

Los datos de entrada están en la carpeta Insumos y nunca se modifican. Los scripts van en la carpeta pipeline y los informes en la carpeta reportes. Las librerías se instalan solo con uv add y los scripts se ejecutan con uv run. Nunca se usa pip.

# Proyecto: pipeline de datos Olist
Objetivo: convertir los 8 archivos CSV de la carpeta Insumos (marketplace brasileño Olist) en un modelo estrella confiable para un tablero.
Reglas generales:
- La base de datos es un solo archivo DuckDB llamado olist.duckdb, con tres esquemas: crudo, limpio y estrella.
- El esquema crudo nunca se modifica después de cargarlo.
- Cada etapa es un script de Python en la carpeta pipeline: 01_perfilar.py, 02_limpiar.py, 03_validar.py y 04_modelar.py. Cada script se puede volver a ejecutar sin fallar (usa CREATE OR REPLACE).
- Los informes se guardan en la carpeta reportes, en formato Markdown y en español.
- Los nombres de tablas y columnas de los esquemas limpio y estrella van en español, en minúscula y sin tildes.
- Nunca se borran filas sin dejarlo escrito en reportes/bitacora.md.
- Ejecute usted mismo los scripts con uv run y muestre el resultado en el chat. El usuario no usa la terminal.
- Las librerías se instalan solo con uv add. Nunca se usa pip.

# Aplicación del pipeline
Una aplicación web local en Python con Flask y arquitectura MVC para operar el pipeline con botones. No lleva agentes de IA adentro: solo ejecuta los scripts de la carpeta pipeline y muestra resultados.
Estructura dentro de la carpeta app: models (lógica), controllers (rutas de Flask), views/templates (páginas HTML), static (estilos) y main.py (inicia en http://localhost:5000).
Pantalla principal:
1. Cuatro botones en orden: "1. Perfilar", "2. Limpiar", "3. Validar" y "4. Modelar". Cada uno ejecuta su script de la carpeta pipeline.
2. Un botón "Ejecutar pipeline completo" que corre las cuatro etapas en orden y se detiene si una falla.
3. Al lado de cada botón: estado (sin ejecutar, correcto o con error), hora de la última ejecución y duración.
4. El botón "4. Modelar" queda deshabilitado mientras reportes/reporte_validacion.md no exista o contenga alguna regla FALLIDA.
5. Un panel "Estado de la base de datos" con las filas de cada tabla de los esquemas crudo, limpio y estrella, y dos cifras grandes: filas de hechos_ventas y suma de precio.
6. Tres pestañas para leer los informes: Inventario, Bitácora y Reporte de validación.
Reglas de la aplicación:
- Cada script se ejecuta como un proceso aparte, con el mismo Python del proyecto.
- La aplicación consulta olist.duckdb en modo solo lectura y cierra la conexión después de cada consulta.
- Flask se instala con uv add. La aplicación se inicia con el archivo iniciar_app.bat, que usa uv run y abre el navegador.

# Secretos y conexión a Supabase

- La cadena de conexión a la base de datos de Supabase está en el archivo .env, en la variable DATABASE_URL. Se lee con python-dotenv.

- Nunca escriba la cadena ni la contraseña dentro del código, de los reportes ni del chat. Nunca muestre el contenido de .env.

- El archivo .env, el archivo olist.duckdb y la carpeta Insumos nunca se suben a GitHub.

- Toda conexión a Supabase usa sslmode=require, se abre para la consulta y se cierra al terminar.

# Tablero analítico Olist
Un tablero web profesional en Python con Flask y arquitectura MVC que responde 7 preguntas de negocio sobre el marketplace Olist. No lleva agentes de IA adentro. Lee siempre del esquema estrella de Supabase (PostgreSQL) usando DATABASE_URL, tanto en local como publicado en Vercel. No lee olist.duckdb.

Las 7 preguntas de negocio:
1. ¿Cuánto vendemos y cómo evolucionan las ventas mes a mes?
2. ¿Qué categorías concentran las ventas? (Pareto)
3. ¿En qué estados de Brasil están nuestros clientes?
4. ¿Cómo pagan los clientes?
5. ¿Entregamos a tiempo?
6. ¿Qué tan satisfechos quedan los clientes y cuánto pesa una entrega tardía?
7. ¿Quiénes son los vendedores que más venden?

Definiciones de negocio (obligatorias):
- Ventas = suma de precio de estrella.hechos_ventas. El flete se muestra aparte.
- Pedidos = cantidad de id_pedido distintos en hechos_ventas.
- Ticket promedio = ventas dividido entre pedidos.
- Clientes = cantidad de id_cliente_unico distintos.
- Las preguntas 4, 5 y 6 se calculan por pedido, no por producto: primero se obtiene la lista de pedidos distintos de hechos_ventas (con los filtros aplicados) y luego se une con dim_pedido. Nunca se cuenta un pedido dos veces.
- Entrega tardía y días de entrega se calculan solo sobre pedidos que tienen dias_entrega.
- Moneda: reales brasileños (R$). Números con punto para miles y coma para decimales.

Filtros del tablero: año de la compra (Todos, 2016, 2017, 2018) y estado del cliente (Todos y cada estado). Todos los indicadores y gráficos responden a los filtros.

Estructura (todo dentro de la carpeta tablero, para publicarla sola en Vercel):
tablero/app/__init__.py            crea la aplicación Flask (función create_app)
tablero/app/models/db.py           conexión a Supabase
tablero/app/models/consultas.py    una función por pregunta de negocio
tablero/app/controllers/           rutas de Flask
tablero/app/views/templates/       páginas HTML
tablero/app/static/css y js        estilos y gráficos
tablero/api/index.py               punto de entrada para Vercel
tablero/vercel.json                configuración de Vercel
tablero/requirements.txt           librerías para Vercel
tablero/iniciar_local.py           inicia el tablero en http://localhost:5000

Reglas del tablero:
- Solo consultas de lectura (SELECT) con parámetros. Nunca se arma SQL pegando texto del usuario.
- Una conexión por petición, con sslmode=require, que se cierra al terminar. Sin sentencias preparadas.
- Las librerías se instalan con uv add. En tablero/requirements.txt van solo las que el tablero necesita en Vercel: flask, psycopg2-binary y python-dotenv. Nunca duckdb ni pandas.
- En local el tablero se inicia con uv run. Nunca se usa pip.
