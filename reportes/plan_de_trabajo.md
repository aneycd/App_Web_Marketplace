# Plan de trabajo del proyecto Olist

Documento de coordinación. Define qué recibe, qué hace, qué entrega y cómo se comprueba el trabajo de cada subagente. No contiene código ni decisiones de implementación: esas corresponden a cada especialista dentro de los límites fijados aquí y en `AGENTS.md`.

---

## 1. Objetivo y alcance

Convertir los 8 CSV de `Insumos/` en un modelo estrella confiable dentro de un único archivo `olist.duckdb` con tres esquemas (`crudo`, `limpio`, `estrella`), y construir una aplicación web local en Flask (MVC) que ejecute el pipeline con botones y muestre los resultados.

**Fuera de alcance:** modificar `Insumos/`, usar `pip`, agregar agentes de IA a la aplicación, o crear tableros analíticos dentro de la app (la app solo opera el pipeline y muestra informes).

---

## 2. Estado inicial verificado

- `Insumos/` contiene los 8 CSV esperados, incluido `olist_customers_dataset (2).csv` (el nombre lleva `" (2)"` y se usa tal cual).
- `pipeline/` y `reportes/` existen y están vacíos.
- `pyproject.toml` declara `duckdb` y `pandas`; **Flask todavía no está instalado**.
- No existe `olist.duckdb`, ni scripts, ni informes, ni carpeta `app/`.

Consecuencia: el trabajo arranca desde cero y las etapas 1 a 4 se ejecutan en secuencia estricta.

---

## 3. Reglas transversales (aplican a todos los subagentes)

1. Responder siempre en español; conservar en su idioma original nombres de archivos, columnas de origen, código y mensajes de error.
2. `Insumos/` es de solo lectura. Ningún subagente escribe, renombra ni reformatea esos archivos.
3. El esquema `crudo` no se modifica después de cargado. Ni el limpiador, ni el validador, ni el modelador escriben en él.
4. Dependencias solo con `uv add`; ejecución de scripts solo con `uv run`. Nunca `pip`.
5. Cada script de `pipeline/` se puede volver a ejecutar sin fallar (`CREATE OR REPLACE`). Un script que falla en la segunda corrida está incompleto.
6. Nombres de tablas y columnas de `limpio` y `estrella`: español, minúsculas, sin tildes, sin espacios, sin duplicados.
7. Ninguna fila se elimina sin quedar registrada en `reportes/bitacora.md`.
8. Todo informe va en `reportes/`, en Markdown y en español. Cifras exactas, nunca aproximadas.
9. El subagente ejecuta sus propios scripts con `uv run`, verifica el resultado real y lo reporta al coordinador para mostrarlo en el chat. El usuario no usa la terminal.
10. Si un subagente encuentra un problema fuera de su alcance, no lo corrige: lo reporta y espera indicación.

---

## 4. Trabajo por subagente

### 4.1. perfilador

**Recibe**
- Los 8 CSV de `Insumos/` sin transformar.
- `AGENTS.md` como referencia de conteos esperados, granos y rarezas conocidas (no como sustituto de la medición real).
- `pyproject.toml` con `duckdb` y `pandas` disponibles.

**Tareas en orden**
1. Crear `olist.duckdb` y el esquema `crudo`.
2. Cargar cada CSV tal como llega: todas las columnas como texto, sin convertir tipos, sin descartar filas, con un parser CSV real (hay BOM, CRLF y saltos de línea dentro de campos).
3. Fijar y documentar el nombre de cada tabla cruda (propuesta: `pedidos`, `clientes`, `articulos_pedido`, `pagos_pedido`, `resenas_pedido`, `productos`, `vendedores`, `categorias_traduccion`). Ese nombre queda congelado y es el contrato para las etapas siguientes.
4. Crear `pipeline/01_perfilar.py` con esa carga, de forma re-ejecutable.
5. Medir y registrar por tabla: número exacto de filas, número de columnas, nombres exactos de columnas, nulos por columna, filas duplicadas según la clave del grano, valores distintos de las claves candidatas, rangos de fechas y de valores monetarios.
6. Verificar la granularidad real frente a la declarada: `pedidos` contra `clientes` (1:1), y máximo de ítems, pagos y reseñas por pedido.
7. Inventariar problemas de calidad **sin corregirlos**: nombres de columnas mal escritos en el origen, categorías sin traducción, pedidos sin ítems, pedidos sin pago, pedidos sin reseña, reseñas con `review_id` reutilizado, pedidos donde la suma de pago no cuadra con ítems más flete, campos nulos con significado de negocio (fechas de aprobación y entrega).
8. Escribir `reportes/inventario.md` con la tabla resumen, el detalle por tabla y una lista numerada de hallazgos que el limpiador deberá resolver o descartar.
9. Confirmar por escrito qué columnas son claves y qué uniones producen multiplicación de filas.

**Entrega**
- `olist.duckdb` con el esquema `crudo` completo (8 tablas).
- `pipeline/01_perfilar.py` ejecutable y re-ejecutable.
- `reportes/inventario.md` con cifras exactas y hallazgos numerados.

**Cómo se comprueba que terminó**
- Las 8 tablas crudas existen y sus conteos coinciden con lo medido y con la tabla de `AGENTS.md`: pedidos 99.441, clientes 99.441, ítems 112.650, pagos 103.886, reseñas 99.224, productos 32.951, vendedores 3.095, traducciones 71. Cualquier diferencia se explica en el informe.
- Todas las columnas crudas son de tipo texto y no falta ninguna columna del CSV.
- Se ejecuta `01_perfilar.py` una segunda vez y termina sin error, con los mismos conteos.
- Existe `reportes/inventario.md` y contiene, por cada tabla, filas, columnas, nulos, duplicados de la clave y rangos.
- Los hallazgos están numerados y ninguno fue corregido en esta etapa.
- No se modificó ningún archivo de `Insumos/`.

---

### 4.2. limpiador

**Recibe**
- El esquema `crudo` poblado (solo lectura).
- `reportes/inventario.md` con los hallazgos numerados.
- Las decisiones de limpieza aprobadas por el usuario (ver Puerta 1).

**Tareas en orden**
1. Leer el inventario y clasificar cada hallazgo en: se corrige, se conserva con nota, o requiere decisión del usuario.
2. Presentar al usuario, antes de tocar datos, la lista de decisiones pendientes con su impacto en filas. Mínimo a decidir: qué hacer con pedidos sin ítems (775), con pedidos sin pago (1), con pedidos sin reseña (768), con reseñas duplicadas por pedido (547 pedidos con más de una, 789 identificadores reutilizados), con productos sin categoría (610), con los 2 productos sin dimensiones, con las 2 categorías sin traducción, con las 441 discrepancias entre pago y suma de ítems más flete, y con los pedidos `canceled`/`unavailable`.
3. Aplicar **solo** las decisiones aprobadas. Ante cualquier problema nuevo, detenerse, reportarlo y preguntar.
4. Construir el esquema `limpio` con nombres en español, minúsculas y sin tildes; convertir tipos de forma explícita (fechas sin zona horaria, montos decimales) y normalizar las columnas mal escritas en el origen a un nombre correcto, dejando la equivalencia anotada.
5. Resolver la traducción de categorías con `categorias_traduccion` y definir cómo se representa una categoría sin traducción (sin inventar valores).
6. Consumir el esquema `crudo` únicamente; nunca escribirlo ni alterarlo.
7. Crear `pipeline/02_limpiar.py` re-ejecutable que reconstruya `limpio` desde cero.
8. Escribir `reportes/bitacora.md`: una entrada por decisión con tabla, columna, qué se hizo, por qué y cuántas filas afectó; más un resumen de conteos de entrada y salida por tabla.

**Entrega**
- Esquema `limpio` completo y coherente con las decisiones aprobadas.
- `pipeline/02_limpiar.py` ejecutable y re-ejecutable.
- `reportes/bitacora.md` con todas las decisiones y sus conteos.

**Cómo se comprueba que terminó**
- Cada decisión registrada tiene los cinco campos exigidos (tabla, columna, qué, por qué, filas afectadas).
- Toda diferencia de filas entre `crudo` y `limpio` está explicada en la bitácora; ninguna eliminación queda sin registro.
- Los conteos del esquema `crudo` no cambiaron respecto del inventario.
- Los nombres del esquema `limpio` cumplen la regla de español, minúsculas y sin tildes; no hay columnas duplicadas.
- Las fechas son de tipo fecha/hora y los montos son numéricos, verificable por muestreo.
- Se ejecuta `02_limpiar.py` dos veces seguidas y la segunda corrida termina sin error y con los mismos conteos.
- Ningún hallazgo fue resuelto por iniciativa propia sin decisión del usuario o sin registro en la bitácora.

---

### 4.3. validador

Este subagente trabaja en **dos pasadas** sobre el mismo archivo `reportes/reporte_validacion.md`. La pasada A habilita al modelador; la pasada B cierra el proyecto de datos y es la que la aplicación usa para habilitar el botón de modelado.

**Recibe**
- Pasada A: esquema `limpio`, `reportes/inventario.md`, `reportes/bitacora.md` y las reglas de negocio indicadas por el usuario.
- Pasada B: esquema `estrella` ya construido, además de lo anterior.
- Nunca recibe permiso de escritura sobre tablas.

**Tareas en orden — pasada A (capa limpia)**
1. Redactar con el usuario la lista de reglas, cada una con nombre, alcance y criterio numérico de aprobación.
2. Verificar, como mínimo: unicidad y no nulidad de la clave de pedido; que cada pedido tenga su cliente; coherencia temporal (aprobación y entrega posteriores a la compra, nulos solo en pedidos cancelados o no disponibles); que todos los productos y vendedores de los ítems existan; precios y fletes no negativos; consistencia entre suma de ítems y suma de pagos con la tolerancia acordada; una reseña por pedido tras el tratamiento definido; conservación justificada de productos sin categoría; cobertura de la traducción de categorías; cumplimiento de las reglas de nombres y de tipos.
3. Registrar cada regla como APROBADA o FALLIDA con la cifra que lo demuestra; si falla, indicar cuántas filas incumplen y mostrar 5 ejemplos.
4. Cerrar la pasada A con un veredicto explícito: el modelo estrella puede o no construirse.
5. Crear `pipeline/03_validar.py` re-ejecutable que reproduzca el informe completo.

**Tareas en orden — pasada B (capa estrella)**
6. Verificar el grano: una fila de hechos por producto dentro de pedido, sin filas duplicadas ni multiplicación por uniones con pagos o reseñas.
7. Verificar que el número de filas de hechos coincide con el de ítems de `limpio` y que la suma de precio coincide exactamente con la de `limpio` (o que la diferencia está explicada y aprobada).
8. Verificar integridad referencial: toda clave de la tabla de hechos existe en su dimensión, y las dimensiones no tienen claves duplicadas.
9. Verificar que no se lee de `crudo` para construir `estrella`.
10. Actualizar `reportes/reporte_validacion.md` con la sección de reglas de la estrella, sin borrar la pasada A, y actualizar `03_validar.py` para que cubra ambas capas.

**Entrega**
- `reportes/reporte_validacion.md` con todas las reglas, cada una APROBADA o FALLIDA y con cifra, más los 5 ejemplos de cada falla.
- `pipeline/03_validar.py` re-ejecutable que regenera ese informe.

**Cómo se comprueba que terminó**
- Toda regla tiene veredicto binario y una cifra que lo respalda; no hay reglas "parciales" ni sin número.
- Pasada A: existe el archivo y su veredicto es explícito; si es FALLIDA, el modelador no arranca.
- Pasada B: existen las reglas de grano, conteo y suma de precio, integridad referencial y origen de datos.
- Se ejecuta `03_validar.py` dos veces y produce el mismo veredicto.
- El validador no modificó ninguna tabla ni archivo de `pipeline/` ajeno al suyo.
- Las cifras del informe coinciden con las que muestra la consulta directa a la base, verificadas en el chat.

---

### 4.4. modelador

**Recibe**
- Esquema `limpio` (única fuente de lectura).
- `reportes/reporte_validacion.md` con veredicto de la pasada A en APROBADA.
- `reportes/inventario.md` y `reportes/bitacora.md` como contexto del grano y de las decisiones.

**Tareas en orden**
1. Confirmar el grano: una fila de hechos por producto dentro de pedido.
2. Definir y documentar el esquema `estrella`: tabla de hechos de ventas y dimensiones de cliente, producto, vendedor, categoría, tiempo y las que el análisis exija (por ejemplo pago o entrega), con sus claves y atributos en español, minúsculas y sin tildes.
3. Construir las dimensiones primero, garantizando una fila por clave.
4. Construir la tabla de hechos uniendo dimensiones sin multiplicar filas: los agregados de pagos y reseñas se resuelven a grano de pedido antes de unirse, y las reseñas se asocian por pedido, nunca por identificador de reseña.
5. Medir filas y suma de precio antes y después, y comparar contra `limpio`.
6. Crear `pipeline/04_modelar.py` re-ejecutable que reconstruya `estrella` desde cero leyendo solo `limpio`.
7. Agregar a `reportes/bitacora.md` una sección "Etapa 4 — Modelo estrella" con la comparación de filas y de suma de precio, y la justificación de cada dimensión. Se usa la bitácora, y no un cuarto informe, para no romper la regla de las tres pestañas de la aplicación.

**Entrega**
- Esquema `estrella` con tabla de hechos y dimensiones.
- `pipeline/04_modelar.py` ejecutable y re-ejecutable.
- Sección del modelo estrella en `reportes/bitacora.md` con la comparación numérica.

**Cómo se comprueba que terminó**
- La tabla de hechos tiene exactamente el número de filas de ítems de `limpio` (referencia: 112.650 si la limpieza no eliminó ítems) y no aparecen filas duplicadas por pedido y producto.
- La suma de precio de la tabla de hechos coincide con la de `limpio`.
- Cada dimensión tiene su clave única y sin nulos.
- Toda clave foránea de hechos existe en su dimensión (cobertura completa).
- Se ejecuta `04_modelar.py` dos veces seguidas sin error y con los mismos resultados.
- La comparación numérica quedó escrita en la bitácora y coincide con la medición en el chat.
- No se escribió en `crudo` ni en `limpio`, y no se modificó ningún script ajeno.

---

### 4.5. arquitecto

**Recibe**
- `AGENTS.md` (sección de la aplicación: pantalla principal y reglas).
- El estado real de la base: nombres de tablas de los tres esquemas y nombres exactos de los informes (`inventario.md`, `bitacora.md`, `reporte_validacion.md`), una vez que el modelador terminó.
- Los nombres de los cuatro scripts de `pipeline/`.

**Tareas en orden**
1. Definir la estructura de la carpeta `app` respetando MVC: `models`, `controllers`, `views/templates`, `static` y `main.py`, y crear las carpetas vacías.
2. Enumerar cada archivo previsto y su responsabilidad en una línea, sin escribir su contenido.
3. Definir el contrato de rutas de Flask: pantalla principal, ejecución de una etapa, ejecución del pipeline completo, consulta del estado de la base de datos y lectura de cada uno de los tres informes. Para cada ruta: método, parámetros, qué datos entrega a la vista y qué códigos de respuesta usa.
4. Definir el modelo de datos de la interfaz: estado por etapa (sin ejecutar, correcto, con error), hora de la última ejecución y duración; filas por tabla de los tres esquemas; las dos cifras grandes (filas de la tabla de hechos y suma de precio); contenido de los tres informes.
5. Definir con precisión la regla de habilitación del botón de modelado a partir de `reportes/reporte_validacion.md` (no existe, o contiene alguna regla FALLIDA).
6. Definir el comportamiento del botón de pipeline completo: orden de las cuatro etapas, detención en el primer fallo y qué se muestra al usuario en ese caso.
7. Definir el arranque: `iniciar_app.bat` con `uv run` y apertura del navegador en `http://localhost:5000`, e indicar quién lo implementa.
8. Escribir `reportes/arquitectura.md` con todo lo anterior.

**Entrega**
- `reportes/arquitectura.md` con estructura de archivos, responsabilidades, contrato de rutas, contrato de datos para las vistas y reglas de habilitación.
- Carpetas vacías de `app/` creadas.

**Cómo se comprueba que terminó**
- Existen las cinco carpetas/archivos previstos de la estructura MVC.
- El documento nombra **cada** archivo que backend y frontend deben crear, sin ambigüedad.
- Cada ruta de la pantalla principal tiene definido qué datos entrega y de dónde salen (base, informe o estado de ejecución).
- La regla del botón de modelado está escrita como condición verificable, no como descripción vaga.
- El documento no contiene lógica implementada ni HTML: solo decisiones y contratos.
- Backend y frontend pueden trabajar en paralelo leyendo únicamente este documento, sin preguntarse entre ellos.

---

### 4.6. backend

**Recibe**
- `reportes/arquitectura.md` como contrato obligatorio.
- El pipeline terminado y la base con los tres esquemas.
- Los informes existentes en `reportes/`.

**Tareas en orden**
1. Instalar Flask con `uv add`.
2. Implementar los modelos: ejecución de cada script como proceso aparte con el mismo Python del proyecto, captura de salida, estado, hora y duración por etapa; ejecución encadenada de las cuatro etapas con detención en el primer fallo; lectura del estado de la base en modo solo lectura cerrando la conexión después de cada consulta; lectura de los informes; cálculo de la habilitación del botón de modelado.
3. Implementar los controladores con exactamente las rutas del contrato, sin agregar ni renombrar.
4. Implementar `app/main.py` para iniciar el servidor en `http://localhost:5000`.
5. Crear `iniciar_app.bat` con arranque por `uv run` y apertura del navegador. Queda en la raíz del proyecto y no toca `pipeline/` ni las plantillas, por lo que no invade el trabajo del frontend.
6. Probar cada ruta y cada botón: ejecución individual, ejecución completa, casos de error, botón deshabilitado y pestañas de informes.

**Entrega**
- `app/models`, `app/controllers` y `app/main.py` funcionando.
- `iniciar_app.bat` en la raíz.
- Evidencia de prueba de cada ruta y de cada botón.

**Cómo se comprueba que terminó**
- Todas las rutas del contrato responden correctamente y no existe ninguna ruta no documentada.
- Al pulsar cada botón se ejecuta el script correspondiente como proceso aparte, con el mismo Python del proyecto, y la interfaz recibe estado, hora y duración reales.
- El pipeline completo respeta el orden y se detiene en el primer fallo, mostrando cuál falló.
- El botón de modelado se deshabilita cuando falta el informe de validación o cuando contiene una regla FALLIDA, y se habilita cuando todas están aprobadas. Se prueba con los tres escenarios.
- Las consultas de estado de la base abren en solo lectura y la conexión se cierra después de cada consulta, sin bloqueos al reejecutar el pipeline.
- Las dos cifras grandes coinciden con la medición directa en la base.
- No se modificaron los scripts de `pipeline/`, los informes ni las plantillas HTML.
- Los conteos de las tablas en la base no cambiaron por el hecho de usar la aplicación.

---

### 4.7. frontend

**Recibe**
- `reportes/arquitectura.md` como contrato obligatorio (rutas y datos que entrega cada una).
- Las carpetas vacías de `app/views/templates` y `app/static`.
- Puede avanzar en paralelo con el backend usando el contrato, sin esperar su código terminado.

**Tareas en orden**
1. Construir la pantalla principal: los cuatro botones en orden (Perfilar, Limpiar, Validar, Modelar), el botón de pipeline completo, el estado al lado de cada botón con hora y duración, y el panel de estado de la base con las filas por tabla y las dos cifras grandes.
2. Representar los tres estados (sin ejecutar, correcto, con error) con color y texto, sin depender solo del color.
3. Reflejar visualmente el bloqueo del botón de modelado y explicar en pantalla por qué está bloqueado.
4. Construir las tres pestañas de informes: Inventario, Bitácora y Reporte de validación, mostrando el contenido en Markdown legible.
5. Crear los estilos en `app/static` con diseño claro y sobrio, en español, legible en pantalla de portátil.
6. Verificar que las plantillas solo usan los datos que entregan las rutas y no contienen lógica de negocio ni acceso a la base.

**Entrega**
- Plantillas HTML en `app/views/templates` y estilos en `app/static`.
- Evidencia visual de los tres estados, del botón bloqueado y de las tres pestañas.

**Cómo se comprueba que terminó**
- Existe la pantalla principal con los cuatro botones en el orden pedido y el botón de pipeline completo.
- Cada botón muestra estado, hora de la última ejecución y duración, y los tres estados se distinguen con color y texto.
- El panel de estado de la base muestra las tablas de los tres esquemas y las dos cifras grandes.
- Las tres pestañas muestran el contenido real de los informes.
- El botón de modelado aparece como no disponible cuando la validación no lo permite y el motivo es visible en pantalla.
- Se revisa a resolución de portátil y no hay desbordes ni texto ilegible.
- Las plantillas no contienen lógica de negocio ni consultas a la base, y no se modificaron modelos ni controladores.

---

## 5. Orden, dependencias y paralelismo

### Secuencia obligatoria

1. perfilador → 2. limpiador → 3. validador (pasada A) → 4. modelador → validador (pasada B) → 5. arquitecto → 6. backend y 7. frontend.

### Dependencias duras

| Etapa | Depende de | Motivo |
|---|---|---|
| limpiador | perfilador | Necesita el esquema `crudo` y los hallazgos numerados del inventario. |
| validador (A) | limpiador | Valida la capa limpia ya construida. |
| modelador | validador (A) | Solo construye si la validación del limpio está APROBADA. |
| validador (B) | modelador | Necesita la capa estrella para verificar grano y conteos. |
| arquitecto | modelador y validador (B) | Necesita la lista real de tablas de los tres esquemas y el veredicto final. |
| backend | arquitecto | El contrato de rutas y datos es obligatorio. |
| frontend | arquitecto | El contrato de datos es obligatorio; no depende del código del backend. |
| integración | backend y frontend | Requiere ambos lados terminados. |

### Trabajo en paralelo

- **backend y frontend** corren simultáneamente después del arquitecto, cada uno contra el contrato. Es el paralelismo principal.
- **arquitecto** puede redactar la estructura de carpetas y el contrato de rutas en paralelo con las etapas 1 a 4, pero **no puede cerrar** el documento hasta que el modelador fije los nombres definitivos de las tablas de `estrella`; de lo contrario el panel de estado de la base quedaría desactualizado.
- Nada más es paralelizable con seguridad: las etapas de datos comparten la misma base y el mismo grano.

### Puertas de decisión con el usuario

- **Puerta 1 (entre perfilador y limpiador):** aprobación de las decisiones de limpieza y de qué filas, si alguna, se pueden eliminar.
- **Puerta 2 (entre validador A y modelador):** el veredicto del limpio debe ser APROBADO.
- **Puerta 3 (después del validador B):** veredicto de la estrella; si hay reglas FALLIDAS, se corrige la etapa de datos correspondiente antes de dar por cerrado el pipeline.
- **Puerta 4 (antes de backend y frontend):** aprobación de `reportes/arquitectura.md`.

### Diagrama de trabajo

```texto
ENTRADA: Insumos/ (8 CSV, solo lectura)

[0] Preparación: olist.duckdb + carpetas pipeline/ y reportes/
    │
    ▼
[1] perfilador ──► esquema crudo + reportes/inventario.md
    │
    │  ◆ PUERTA 1: el usuario aprueba las decisiones de limpieza
    ▼
[2] limpiador ──► esquema limpio + reportes/bitacora.md
    │
    ▼
[3] validador (pasada A: limpio) ──► reportes/reporte_validacion.md
    │
    │  ◆ PUERTA 2: veredicto APROBADO (si FALLA, vuelve a [2])
    ▼
[4] modelador ──► esquema estrella + sección en bitacora.md
    │
    ▼
[3] validador (pasada B: estrella) ──► actualiza reporte_validacion.md
    │
    │  ◆ PUERTA 3: veredicto de la estrella
    ▼
[5] arquitecto ──► reportes/arquitectura.md + carpetas de app/
    │
    │  ◆ PUERTA 4: contrato aprobado
    │
    ├───────────────────┐
    ▼                   ▼
[6] backend         [7] frontend        ◄── EN PARALELO
    │                   │
    └─────────┬─────────┘
              ▼
     Integración y aceptación final
     (botones, estados, bloqueo de Modelar,
      panel de base, tres pestañas, arranque con iniciar_app.bat)

DEPENDENCIAS CLAVE
  [1] → [2] → [3A] → [4] → [3B] → [5] → ([6] ∥ [7]) → integración
  [5] puede iniciarse en borrador durante [1]…[4],
      pero se cierra solo después de [4] y [3B].
```

---

## 6. Criterios de aceptación final

- `olist.duckdb` contiene los tres esquemas, con nombres en español, minúsculas y sin tildes.
- El esquema `crudo` conserva los conteos originales; toda diferencia en `limpio` está en la bitácora.
- `reporte_validacion.md` no contiene ninguna regla FALLIDA.
- La tabla de hechos respeta el grano producto dentro de pedido, con filas y suma de precio iguales a las de `limpio`.
- Los cuatro scripts se ejecutan en orden con `uv run`, y cada uno se puede repetir sin fallar.
- La aplicación arranca con `iniciar_app.bat` en `http://localhost:5000`, ejecuta las cuatro etapas y el pipeline completo con detención en el primer fallo, muestra estado, hora y duración por etapa, bloquea Modelar según la validación, muestra el estado de la base con las dos cifras grandes y permite leer los tres informes.
- No se usó `pip` en ningún momento y no se modificó ningún archivo de `Insumos/`.

---

## 7. Estado de ejecución

### Entrega 1 de 7 — perfilador — **TERMINADA** (2026-12-02)

**Resultado**
- `olist.duckdb` creado con los esquemas `crudo`, `limpio` y `estrella`.
- Esquema `crudo` completo: 8 tablas, 550.759 filas, 47 columnas, todas `VARCHAR`.
- `pipeline/01_perfilar.py` ejecutado con `uv run` y re-ejecutado una segunda vez sin error y con conteos idénticos.
- `reportes/inventario.md` escrito con cifras exactas y 10 hallazgos numerados.
- `Insumos/` intacto; no se usó `pip`.

**Contrato de nombres congelado para las etapas siguientes** (reemplaza la propuesta del punto 4.1.3):

| Tabla cruda | Archivo | Filas | Columnas |
|---|---|---:|---:|
| `crudo.pedidos` | `olist_orders_dataset.csv` | 99.441 | 8 |
| `crudo.clientes` | `olist_customers_dataset (2).csv` | 99.441 | 5 |
| `crudo.items` | `olist_order_items_dataset.csv` | 112.650 | 7 |
| `crudo.pagos` | `olist_order_payments_dataset.csv` | 103.886 | 5 |
| `crudo.resenas` | `olist_order_reviews_dataset.csv` | 99.224 | 7 |
| `crudo.productos` | `olist_products_dataset.csv` | 32.951 | 9 |
| `crudo.vendedores` | `olist_sellers_dataset.csv` | 3.095 | 4 |
| `crudo.traduccion` | `product_category_name_translation.csv` | 71 | 2 |

**Cifras principales de los hallazgos**
- Productos sin categoría: 610 (también sin nombre, descripción ni fotos).
- `review_id` repetidos: 789 identificadores distintos, 1.603 filas involucradas; 547 pedidos con más de una reseña (máximo 3).
- Pedidos sin ítems: 775. Pedidos sin pago: 1 (`bfbd0f9bdef84302105ad712db648a6c`). Pedidos sin reseña: 768.
- Categorías sin traducción: 2 (`pc_gamer`, `portateis_cozinha_e_preparadores_de_alimentos`).
- Fechas incoherentes: 166 despachos anteriores a la compra, 23 entregas anteriores al despacho, 189 pedidos afectados en total (sin solapamiento).
- Ciudades de vendedor con `/`, `,` o dígitos: 18 vendedores.
- Clientes: 99.441 `customer_id` frente a 96.096 `customer_unique_id`; 2.997 personas con más de un `customer_id`.
- Productos sin dimensiones: 2.
- Comparación pago vs ítems + flete al centavo: 639 pedidos con diferencia (la referencia de 441 de `AGENTS.md` no se reproduce; tolerancia pendiente para el validador).

**Siguiente subagente: limpiador.**
Debe leer `reportes/inventario.md`, respetar el esquema `crudo` como solo lectura y presentar las decisiones de limpieza al usuario antes de tocar datos (Puerta 1).

---

### Entrega 2 de 7 — limpiador — **TERMINADA** (2026-12-02)

**Resultado**
- `olist.duckdb` con el esquema `limpio` construido leyendo únicamente `crudo`: 8 tablas, **545.762 filas**, 44 columnas, todas con nombres en español, minúscula y sin tildes.
- `pipeline/02_limpiar.py` ejecutado con `uv run python pipeline/02_limpiar.py` y re-ejecutado una segunda vez: sin error, con conteos y métricas idénticas (`reportes/_metricas_limpio.json`).
- `reportes/bitacora.md` escrito con el resumen de filas, las 7 decisiones (tabla, columna, qué, por qué y filas afectadas), las equivalencias de nombres, las verificaciones y las incidencias.
- `crudo` intacto (99.441 / 99.441 / 112.650 / 103.886 / 99.224 / 32.951 / 3.095 / 71) e `Insumos/` sin modificar. No se usó `pip`.

**Conteos del esquema `limpio`**

| Tabla | Filas `crudo` | Filas `limpio` | Diferencia | Motivo |
|---|---:|---:|---:|---|
| `pedidos` | 99.441 | 99.441 | 0 | Se agregó `fecha_inconsistente`. |
| `clientes` | 99.441 | 99.441 | 0 | Normalización de ciudad y estado. |
| `items` | 112.650 | 112.650 | 0 | Renombres y tipos. |
| `pagos` | 103.886 | 99.440 | −4.446 | Una fila por pedido (decisión 5). |
| `resenas` | 99.224 | 98.673 | −551 | Una fila por pedido (decisión 4). |
| `productos` | 32.951 | 32.951 | 0 | Categoría y traducción. |
| `vendedores` | 3.095 | 3.095 | 0 | Normalización de ciudad y estado. |
| `traduccion` | 71 | 71 | 0 | Tabla de apoyo conservada. |
| **Total** | **550.759** | **545.762** | **−4.997** | Solo por las agregaciones de pagos y reseñas. |

**Cifras principales**
- Pedidos con `fecha_inconsistente = true`: **189** (166 despacho anterior a la compra + 23 entrega anterior al despacho, sin solapamiento).
- Productos con `categoria = 'sin_categoria'`: **610**.
- Categorías sin traducción: **2** (`pc_gamer` con 3 productos y `portateis_cozinha_e_preparadores_de_alimentos` con 10), **13 productos** en total.
- Sumas: `precio` **13.591.643,70**; `flete` **2.256.599,44**; `total_pagado` **16.008.872,12** (idénticas a `crudo`).
- Pedidos sin ítems 775, sin pago 1 y sin reseña 768: conservados.

**Incidencia abierta para el validador**
- 1 vendedor tiene `ciudad = '4482255'` (valor puramente numérico en el origen). La decisión 6 solo corta en `/`, `,` o `\`, así que el valor se conservó sin cambios; queda reportado en la bitácora para decisión del usuario.

**Siguiente subagente: validador (pasada A, capa limpia).**
Debe leer `reportes/bitacora.md`, `reportes/inventario.md` y el esquema `limpio`, redactar las reglas con el usuario y dejar en `reportes/reporte_validacion.md` un veredicto APROBADA/FALLIDA por regla, con `pipeline/03_validar.py` re-ejecutable. Sin permiso de escritura sobre las tablas.

---

### Entrega 3 de 7 — validador (pasada A, capa limpia) — **TERMINADA** (2026-12-02)

**Resultado**
- `pipeline/03_validar.py` creado; ejecutado con `uv run python pipeline/03_validar.py` y re-ejecutado dos veces más: sin error y con el mismo veredicto (el informe solo cambia en la marca de tiempo de la corrida).
- `reportes/reporte_validacion.md` escrito en español con las 8 reglas, cada una con su veredicto, su cifra y la definición de la consulta usada, más las tres sumas de control y la confirmación de no modificación.
- Base abierta con `read_only=True`. Huella de filas y columnas de las 16 tablas de `crudo` y `limpio` idéntica antes y después de la corrida: no se modificó ninguna tabla ni se corrigió ningún dato.

**Las 8 reglas — 8 APROBADAS de 8**

| # | Regla | Resultado | Cifra que lo demuestra |
|---|---|---|---|
| 1 | Filas y unicidad de `limpio.pedidos` | APROBADA | crudo 99.441 / limpio 99.441 filas; 99.441 claves distintas; 0 repetidas; 0 nulos |
| 2 | Filas de `limpio.items` | APROBADA | crudo 112.650 / limpio 112.650 filas |
| 3 | Sumas de precio y flete de `items` | APROBADA | precio 13.591.643,70 = 13.591.643,70; flete 2.256.599,44 = 2.256.599,44 |
| 4 | Suma de pagos de `pagos` | APROBADA | 16.008.872,12 = 16.008.872,12 |
| 5 | Unicidad de `id_pedido` en `resenas` y `pagos` | APROBADA | `resenas` 98.673 filas / 0 repetidos; `pagos` 99.440 filas / 0 repetidos |
| 6 | Rangos de `calificacion`, `precio` y `flete` | APROBADA | 0 calificaciones fuera de 1..5; 0 items con monto nulo o negativo |
| 7 | Coherencia temporal de la entrega | APROBADA | 0 pedidos con `fecha_entrega < fecha_compra` (96.476 pedidos con entrega comparados) |
| 8 | Integridad referencial de `items` | APROBADA | 0 items sin pedido, 0 sin producto, 0 sin vendedor (112.650 items) |

**Las tres sumas (reglas 3 y 4)**

| Concepto | `crudo` | `limpio` | Diferencia |
|---|---:|---:|---:|
| Suma de precio | 13.591.643,70 | 13.591.643,70 | 0,00 |
| Suma de flete | 2.256.599,44 | 2.256.599,44 | 0,00 |
| Suma de pagos | 16.008.872,12 | 16.008.872,12 | 0,00 |

**Veredicto:** la capa `limpio` **HABILITA** al modelador. Puerta 2 superada.

**Incidencia heredada de la etapa 2 (no bloquea):** 1 vendedor (`ceb7b4fb9401cd378de7886317ad1b47`, RJ) conserva `ciudad = '4482255'`. No incumple ninguna de las 8 reglas y queda para decisión del usuario.

**Siguiente subagente: modelador.**
Debe leer únicamente `limpio`, construir `estrella` con grano producto dentro de pedido y registrar en `reportes/bitacora.md` la comparación de filas y de suma de precio frente a `limpio`.

---

### Entrega 4 de 7 — modelador — **TERMINADA** (2026-12-02)

**Resultado**
- `pipeline/04_modelar.py` creado; ejecutado con `uv run python pipeline/04_modelar.py` y re-ejecutado una segunda vez: sin error, con conteos idénticos y `reportes/_metricas_estrella.json` idéntico byte a byte (mismo SHA-256).
- Esquema `estrella` construido leyendo **únicamente** `limpio`: 6 tablas, **348.352 filas** en total. El script audita su SQL y falla si alguna sentencia menciona `crudo.`; la huella de filas y columnas de `crudo` y `limpio` quedó idéntica antes y después de la corrida.
- `reportes/bitacora.md` ampliado con la sección **“Etapa 4 — Modelo estrella”**: grano, justificación de cada dimensión, comparación numérica, huérfanos, unicidad e incidencias.

**Tablas del esquema `estrella`**

| Tabla | Grano | Filas | Clave |
|---|---|---:|---|
| `dim_cliente` | una fila por `id_cliente` | 99.441 | `id_cliente` |
| `dim_producto` | una fila por `id_producto` | 32.951 | `id_producto` |
| `dim_vendedor` | una fila por `id_vendedor` | 3.095 | `id_vendedor` |
| `dim_fecha` | un día del calendario (2016-09-04 a 2018-10-17) | 774 | `fecha` |
| `dim_pedido` | una fila por `id_pedido` | 99.441 | `id_pedido` |
| `hechos_ventas` | una fila por producto dentro de pedido | 112.650 | (`id_pedido`, `numero_item`) |

**Comparación con `limpio.items`**

| Concepto | `limpio.items` | `hechos_ventas` | Diferencia |
|---|---:|---:|---:|
| Filas | 112.650 | 112.650 | **0** |
| Suma de `precio` | 13.591.643,70 | 13.591.643,70 | **0,00** |
| Suma de `flete` | 2.256.599,44 | 2.256.599,44 | **0,00** |

**Cifras principales**
- Filas huérfanas en `hechos_ventas`: **0** para cliente, producto, vendedor, fecha y pedido.
- Claves de dimensión duplicadas y nulas: **0** en las 5 dimensiones.
- `dim_fecha.dia_semana`: entero ISO, 1 = lunes … 7 = domingo (`isodow`), rango verificado 1..7.
- `dim_producto.peso_gramos`: `INTEGER`; 32.949 con peso y 2 `NULL` (los productos sin dimensiones del origen).
- `dim_pedido`: 1 pedido sin pago con `total_pagado = 0,00`, `n_pagos = 0` y `tipo_pago_principal = NULL`; 768 pedidos sin reseña con `calificacion = NULL`; 2.965 pedidos con `dias_entrega = NULL`; 6.535 entregas tardías; 189 con `fecha_inconsistente = true`.

**Siguiente subagente: validador (pasada B, capa estrella).**
Debe verificar sobre `estrella` el grano, el conteo y la suma de precio frente a `limpio.items`, la integridad referencial de las 5 dimensiones, la unicidad de sus claves y el origen de datos, actualizando `03_validar.py` y `reporte_validacion.md` sin borrar la pasada A. Después de esa validación (Puerta 3) sigue el **arquitecto**.

---

### Entrega 5 de 7 — arquitecto — **TERMINADA** (2026-12-02)

**Resultado**
- `reportes/arquitectura.md` escrito: objetivo y límites de la app, árbol completo de `app/`, separación MVC, contrato de datos backend→vista, contrato de rutas, reglas de negocio (estado, persistencia, habilitación de Modelar, lectura solo lectura), ejecución de scripts, arranque, riesgos y criterios de aceptación.
- Carpetas creadas y vacías dentro de `app/`: `models`, `controllers`, `views`, `views/templates`, `views/templates/partials`, `static`, `static/css`, `static/js`, más las de ejecución `estado` y `estado/logs` (11 carpetas, cada una con `.gitkeep`). No se escribió lógica ni HTML.
- No se modificaron `AGENTS.md`, `pipeline/` (4 scripts), `reportes/` (3 informes) ni `olist.duckdb`.

**Cifras principales**
- Rutas de Flask: **8** (7 propias + el servicio estático de Flask): `GET /`, `POST /api/etapas/<etapa_id>/ejecutar`, `POST /api/pipeline/ejecutar`, `GET /api/estado`, `GET /api/base-datos`, `GET /api/informes/<informe_id>`, `GET /informes/<informe_id>` y `GET /static/<path>`.
- Archivos previstos: **26** (3 `__init__.py`, 7 modelos, 4 controladores, 8 plantillas, 2 estáticos, `main.py` y `config.py`) más `iniciar_app.bat` en la raíz y los archivos de ejecución (`estado_ejecucion.json` y 4 logs).
- Esquemas y tablas del panel de base fijados: `crudo` 8 tablas / 550.759 filas, `limpio` 8 tablas / 545.762 filas, `estrella` 6 tablas / 348.352 filas; cifras grandes `hechos_ventas` = 112.650 filas y suma de `precio` = 13.591.643,70.

**Decisiones clave que backend y frontend deben respetar**
- Ejecución **asíncrona**: los POST responden 202 y el cliente consulta `GET /api/estado` cada 2 s; un solo trabajo a la vez (lock global, 409 si ya hay uno en curso).
- Estado persistido en `app/estado/estado_ejecucion.json` con escritura atómica; logs en `app/estado/logs/` truncados a 200 KB; timeout de 600 s por etapa.
- Habilitación de Modelar: `existe(reporte_validacion.md) AND tamaño > 0 AND no contiene \bFALLIDA\b` (mayúsculas, evaluado en cada petición); se aplica con 423 en el POST y justo antes de la etapa 4 del pipeline.
- DuckDB siempre `read_only=True`, una conexión por panel y cierre en `finally`; si la base está ocupada, `disponible: false` con mensaje.
- Dependencias nuevas solo con `uv add`: `flask` y `markdown`. Nunca `pip`.

**Siguiente subagente: backend.**
Debe leer `reportes/arquitectura.md` como contrato obligatorio, instalar Flask con `uv add`, implementar los 16 archivos de `app/` (raíz, `models/` y `controllers/`) y `iniciar_app.bat`, y probar las 8 rutas. El frontend avanza en paralelo con el mismo documento.



---

### Publicación en Supabase — **TERMINADA** (2026-12-09)

**Resultado**
- `pipeline/05_publicar_supabase.py` creado; ejecutado con `uv run python pipeline/05_publicar_supabase.py` y re-ejecutado una segunda vez: ambas corridas terminaron sin error y con verificación 6/6.
- Modelo estrella local replicado en el esquema `estrella` de Supabase (PostgreSQL 17.12), con `sslmode=require` añadido en memoria y sin reescribir el `.env`.
- `reportes/publicacion_supabase.md` escrito con la comparativa, los tipos, las llaves, los índices, las incidencias y la confirmación de no exposición de secretos.

**Filas publicadas por tabla**

| Tabla | DuckDB | Supabase | Coincide |
|---|---:|---:|---|
| `dim_cliente` | 99.441 | 99.441 | SÍ |
| `dim_producto` | 32.951 | 32.951 | SÍ |
| `dim_vendedor` | 3.095 | 3.095 | SÍ |
| `dim_fecha` | 774 | 774 | SÍ |
| `dim_pedido` | 99.441 | 99.441 | SÍ |
| `hechos_ventas` | 112.650 | 112.650 | SÍ |
| **Total** | **348.352** | **348.352** | **SÍ** |

**Sumas comparadas**
- `sum(precio)` en `hechos_ventas`: DuckDB **13.591.643,70** = Supabase **13.591.643,70** (diferencia 0,00).

**Ejecución y tiempos**
- Primera corrida: 91,1 s. Segunda corrida (re-ejecutabilidad): 90,5 s.
- Solo se escribió el esquema `estrella`; `public` quedó con 0 tablas.
- `olist.duckdb` abierto en solo lectura (fecha de modificación 2026-12-02 20:44:43, intacta); `crudo` y `limpio` sin cambios.
- La cadena de conexión, el usuario y la contraseña no se mostraron en ningún archivo, informe ni salida.

**Rutas**
- Script: `pipeline/05_publicar_supabase.py`
- Informe: `reportes/publicacion_supabase.md`

---

### Arquitectura del tablero — **TERMINADA** (2026-12-09)

**Resultado**
- `reportes/arquitectura_tablero.md` escrito con: objetivo y límites, árbol completo de `tablero/` con la responsabilidad y la capa (modelo/vista/controlador) de cada archivo, contrato de las rutas de Flask, contrato exacto del JSON de `/api/datos` con ejemplos de cifras reales, tabla de tablas y columnas del esquema `estrella` por cada pregunta de negocio, modelo de conexión a Supabase, diferencia local/Vercel, riesgos con sus mitigaciones y criterios de aceptación para backend y frontend.
- Estructura creada dentro de `tablero/`: **11 carpetas** contando la raíz `tablero` (`tablero`, `app`, `app/models`, `app/controllers`, `app/views`, `app/views/templates`, `app/views/templates/partials`, `app/static`, `app/static/css`, `app/static/js`, `api`) y **21 archivos** marcadores, todos vacíos, con un docstring o un comentario de una línea. Ninguno contiene lógica ni HTML real.
- No se modificaron `AGENTS.md`, `app/`, `pipeline/` (5 scripts), `Insumos/`, `olist.duckdb` ni los informes existentes; de `reportes/` solo se añadieron este bloque y `arquitectura_tablero.md`.
- No se usó `pip`. La carpeta `app/` de la aplicación del pipeline quedó intacta: el tablero es un proyecto independiente.

**Cifras principales**
- Rutas de Flask definidas: **5** (4 propias + el servicio estático implícito de Flask): `GET /`, `GET /api/filtros`, `GET /api/datos`, `GET /salud` y `GET /static/<path>`.
- Archivos marcadores: **21**; carpetas: **11**.
- Bloques del JSON de `/api/datos`: **9** (`meta`, `indicadores`, `ventas_por_mes`, `categorias`, `estados`, `pagos`, `entrega_por_mes`, `satisfaccion`, `vendedores`).
- Cifras de referencia fijadas para la aceptación: ventas **13.591.643,70**; pedidos **98.666**; clientes **95.420**; ticket **137,75**; calificación por pedido **4,10**; entrega tardía **6,77 %** (6.535 de 96.476 pedidos medidos); filtro `anio=2018&estado=SP`: ventas **2.975.757,23**, pedidos **23.741**, clientes **23.184**, ticket **125,34**, calificación **4,20**, tardanza **5,00 %**.

**Decisiones clave que backend y frontend deben respetar**
- Fuente única: esquema `estrella` de Supabase con `DATABASE_URL` y `sslmode=require`. Prohibido `olist.duckdb`, `duckdb`, `pandas`, `crudo` y `limpio`, tanto en local como en Vercel.
- Una sola petición `/api/datos` devuelve los 9 bloques, con una conexión por petición y cierre garantizado; una sola llamada desde el navegador para no multiplicar la latencia del pooler.
- `anio` o `estado` fuera de la lista real responden **400** con el formato de error uniforme; un filtro válido sin datos responde **200** con ceros, `null` en los ratios y advertencias.
- `calificacion_promedio` y todas las preguntas 4, 5 y 6 se calculan **por pedido** (universo `DISTINCT id_pedido` + `dim_pedido`), nunca por ítem. La tardanza se mide sobre pedidos con `dias_entrega`.
- `/salud` responde 200 con `{ok: true}` y jamás devuelve la cadena, el host ni las credenciales.
- Vercel: Root Directory `tablero`, `requirements.txt` con solo `flask`, `psycopg2-binary` y `python-dotenv`, `DATABASE_URL` como variable de entorno del proyecto, sin estado en disco ni conexiones globales.

**Siguiente subagente: backend del tablero.**
Debe leer `reportes/arquitectura_tablero.md` como contrato obligatorio e implementar `app/__init__.py`, `app/config.py`, `app/models/db.py`, `app/models/consultas.py`, `app/controllers/` (`tablero.py`, `api.py`, `salud.py`), `api/index.py`, `vercel.json`, `requirements.txt` e `iniciar_local.py`, con las 9 ramas de consulta sobre `estrella` y las 5 rutas. El frontend avanza en paralelo con el mismo documento.

---

### Backend del tablero — **TERMINADA** (2026-12-09)

**Resultado**
- Backend completo dentro de `tablero/`, sin tocar `pipeline/`, `app/` (la aplicación del pipeline), `Insumos/`, `olist.duckdb` ni las plantillas HTML/CSS/JS.
- `app/config.py`: lectura de `DATABASE_URL` con `python-dotenv` desde `tablero/.env` y desde el `.env` de la raíz (rutas resueltas con `__file__`), `override=False`, detección del marcador `PEGUE_AQUI_SU_CADENA`, constantes de timeout, límite de listas, moneda y esquema.
- `app/models/db.py`: una conexión por petición con `psycopg2`, `RealDictCursor`, `autocommit`, `connect_timeout=5`, `statement_timeout=8000 ms`, sesión `default_transaction_read_only=on`, `sslmode=require` añadido en memoria solo si falta y cierre garantizado en `finally`. Redacción de cadena, host, usuario y contraseña en los mensajes de log.
- `app/models/consultas.py`: una función por bloque (`indicadores`, `ventas_por_mes`, `categorias`, `estados`, `pagos`, `entrega_por_mes`, `satisfaccion`, `vendedores`), más `listar_filtros` y `validar_filtros`; todo con parámetros `%(nombre)s`, año por rango de fechas sobre `fecha_compra` y preguntas 4, 5 y 6 por pedido (universo `DISTINCT id_pedido` unido a `dim_pedido`; en `pagos` sin filtros, todos los pedidos con pago).
- `app/controllers/tablero.py` (`GET /`), `api.py` (`GET /api/filtros`, `GET /api/datos`), `salud.py` (`GET /salud`); errores uniformes del catálogo, sin `str(exc)` al cliente.
- `app/__init__.py` con `create_app()`: blueprints, `template_folder`/`static_folder` desde `__file__`, `JSON_SORT_KEYS=False`, UTF-8, y manejo 404/405/500 en JSON para `/api/*` y `/salud`, HTML para el resto.
- `api/index.py` con `sys.path` resuelto para Vercel y `app = create_app()`; `iniciar_local.py` en `http://localhost:5000` (host `127.0.0.1`, `debug` apagado salvo `TABLERO_DEBUG=1`); `vercel.json` y `requirements.txt` (solo `flask`, `psycopg2-binary`, `python-dotenv`).
- Pruebas con `uv run python tablero/iniciar_local.py` y peticiones HTTP reales: reconciliación mensual exacta al centavo.

**Cifras obtenidas con filtros "Todos"**

| Indicador | Valor |
|---|---:|
| Ventas (`sum(precio)`) | R$ 13.591.643,70 |
| Flete (`sum(flete)`) | R$ 2.256.599,44 |
| Pedidos (`count(distinct id_pedido)`) | 98.666 |
| Ticket promedio | R$ 137,75 |
| Clientes (`count(distinct id_cliente_unico)`) | 95.420 |
| Mes de mayor venta | 2017-11 — R$ 1.010.271,37 |
| Primera categoría | `health_beauty` — R$ 1.258.681,34 (9,26 %) |
| Primer estado | `SP` — R$ 5.202.955,05 (38,28 %) |
| Pedidos con tarjeta de crédito | 74.975 — 75,40 % |
| Calificación promedio por pedido | 4,10 |
| Entregas tardías | 6,77 % (6.535 de 96.476 pedidos medidos) |
| Días promedio de entrega | 12,50 días (96.476 pedidos medidos) |

**Filtro `anio=2018`:** ventas **R$ 7.386.050,80**, pedidos **53.775**, 9 meses con ventas; coincide exactamente con la suma de `ventas_por_mes`.
**Filtro `anio=2018&estado=SP`:** ventas **R$ 2.975.757,23**, pedidos **23.741**, clientes **23.184**, ticket **R$ 125,34**, calificación **4,20**, tardanza **5,00 %** (igual que la arquitectura 4.12 y 9.1).

**Reconciliación mensual**
- `sum(ventas_por_mes[].ventas)` = **13.591.643,70** = `indicadores.ventas` (diferencia 0,00).
- `sum(ventas_por_mes[].pedidos)` = **98.666** = `indicadores.pedidos` (diferencia 0).
- Con `anio=2018`: **7.386.050,80** y **53.775**, también exactos.

**Endpoints probados**

| Método y ruta | Código | Comprobación |
|---|---:|---|
| `GET /` | 200 | Renderiza la plantilla marcador sin romper (el frontend la reemplaza). |
| `GET /salud` | 200 | `ok: true`, `base_datos: disponible`, `esquema: estrella`, `tablas: 6`, `latencia_ms` y `generado_en`. |
| `GET /salud` con `DATABASE_URL=PEGUE_AQUI_SU_CADENA` | 503 | `configuracion_incompleta`, sin cadena ni credenciales. |
| `GET /salud` con una cadena temporal inalcanzable | 503 | `base_datos_no_disponible`, sin cadena ni credenciales. |
| `GET /api/filtros` | 200 | Años 2016, 2017 y 2018 con `Todos` primero; 27 UF con `Todos` primero. |
| `GET /api/datos` | 200 | JSON completo de los 9 bloques; guardado y verificado. |
| `GET /api/datos?anio=2018` | 200 | Ventas R$ 7.386.050,80; JSON guardado. |
| `GET /api/datos?anio=2018&estado=SP` | 200 | Escenario adicional del contrato; cifras exactas. |
| `GET /api/datos?anio=abc` | 400 | `parametro_invalido` con `valores_permitidos`. |
| `GET /api/datos?estado=XX` | 400 | `parametro_invalido` con `valores_permitidos`. |
| `GET /api/datos?anio=2016&estado=AC` | 200 | Filtro válido sin datos: ceros, `null` y advertencia. |
| `GET /api/noexiste` | 404 | JSON `no_encontrado`. |
| `POST /api/datos` | 405 | JSON `metodo_no_permitido`. |

Las respuestas JSON usan `application/json; charset=utf-8`; `/api/datos` y `/api/filtros` llevan `Cache-Control: public, max-age=60, stale-while-revalidate=300` y `/salud` usa `no-store`.

**Decisiones e incidencias**
- **Pagos:** la arquitectura 4.7 fija el denominador en **99.440 pedidos con pago** y 5 tipos, incluidos 3 `not_defined`. Esos 3 pedidos están entre los 775 sin ítems, que no pueden asignarse a un año ni a un estado. Para respetar la cifra contractual, la rama `pagos` **sin filtros** usa todos los pedidos con pago de `dim_pedido`; **con** filtro de año o estado usa el universo filtrado. Queda documentado aquí porque contradice parcialmente la regla general 5.3.4.
- **Certificación de la rama de satisfacción:** se calcula sobre el universo de pedidos con ítems (`97917` pedidos con calificación); el promedio `4,10`, los promedios por puntualidad `4,23` / `2,27` y la distribución 1..5 coinciden exactamente con la arquitectura 4.9.
- **Puerto 5000:** durante la prueba había un servidor Flask ajeno (`python -m flask run`, PID 26468, iniciado el 2026-11-11) ocupando el puerto. Se detuvo para poder levantar `tablero/iniciar_local.py`; no se modificó ningún archivo del proyecto por ello. El servidor del tablero se detuvo al terminar.
- **Latencia:** `/salud` respondió en 0,8–1,4 s; `/api/datos` entre ~4 y ~10 s según caché, dentro de `statement_timeout=8 s` por sentencia y del `maxDuration=30 s` declarado.
- **Secretos:** `.env` solo se leyó; no se mostró su contenido ni la cadena, el usuario, la contraseña o el host en código, informes, logs ni respuestas. Las dos pruebas de error de `/salud` se hicieron con variables temporales y no expusieron credenciales.
- **Frontend intacto:** `app/views/templates/*` y `app/static/*` siguen siendo los marcadores. No se usó `pip`; solo `uv run`.

**Archivos escritos**
`tablero/app/config.py`, `tablero/app/__init__.py`, `tablero/app/models/db.py`, `tablero/app/models/consultas.py`, `tablero/app/controllers/tablero.py`, `tablero/app/controllers/api.py`, `tablero/app/controllers/salud.py`, `tablero/api/index.py`, `tablero/iniciar_local.py`, `tablero/vercel.json`, `tablero/requirements.txt` y este bloque del plan.

**Siguiente subagente: frontend del tablero.**
Debe leer `reportes/arquitectura_tablero.md` y consumir `/api/filtros` y `/api/datos` con el contrato de la sección 4; construir `base.html`, `index.html`, `error.html`, CSS y JS en `tablero/app/views/templates` y `tablero/app/static`, sin tocar modelos ni controladores.

---

### Frontend del tablero — **TERMINADA** (2026-12-09)

**Resultado**
- Pantalla única en `tablero/app/views/templates` y `tablero/app/static`, consumiendo solo `GET /api/filtros` y `GET /api/datos`; no se modificaron modelos, controladores, `app/__init__.py`, `api/index.py` ni `iniciar_local.py`.
- Cabecera con título «Tablero Olist · Marketplace», subtítulo, etiqueta de fuente de datos y pie «Universidad Fundepos · Técnico en IA Empresarial · Módulo 4» con la fecha de `meta.generado_en`.
- Filtros de año y estado con opciones servidas por Jinja y refrescadas con `/api/filtros` (se conserva la selección), botón «Limpiar filtros» y actualización por `fetch` sin recargar la página.
- Seis tarjetas de indicadores: ventas (con «Flete aparte»), pedidos, ticket promedio, clientes, calificación promedio y entregas tardías; siete tarjetas con la pregunta completa, gráfico Chart.js y una frase de lectura calculada debajo.
- Estados visibles sin leer código: «Cargando datos...», vacío («Sin datos para este filtro.»), error de `/api/datos` arriba leyendo `error.mensaje`, advertencias y aviso propio si Chart.js no está disponible. Avisos con `aria-live`; paneles y tabla con etiquetas accesibles.
- Gráficos destruidos y recreados con `chart.destroy()` en cada actualización; nunca se usa `innerHTML` con datos de la API (`textContent` y `createElement`).

**Diseño**
- Fondo `#F6F7F9`, tarjetas blancas con borde `#E3E7EE`, paleta `#22304C` / `#B4552F` / `#2E7D5B` / `#5C6B85`, sin degradados, sombras ni emojis; tipografía del sistema; cifras KPI de 28 px en negrita (22 px en móvil).
- Rejilla de 2 columnas con la pregunta 1 a ancho completo y 1 columna en móvil; `min-width: 0` y tablas con envoltura para que no haya scroll horizontal.
- Números en formato `es-CO` con punto de miles y coma decimal, prefijo `R$` y frases con mill./mil; tipos de pago traducidos (Tarjeta de crédito, Boleto bancario, Bono, Tarjeta débito, No definido).

**Verificación**

| Comprobación | Resultado |
|---|---|
| `GET /` | 200, 8.933 bytes; cabecera, 6 KPI, 7 tarjetas y pie presentes. |
| `GET /static/css/estilos.css` | 200, 10.871 bytes. |
| `GET /static/js/tablero.js` | 200, 25.912 bytes. |
| `GET /static/js/graficos.js` | 200, 17.447 bytes. |
| `GET /api/filtros` | 200; Todos, 2016, 2017, 2018 y 27 UF. |
| `GET /api/datos?anio=Todos&estado=Todos` | 200, 9.352 bytes; ventas R$ 13.591.643,70, 98.666 pedidos, ticket R$ 137,75, 95.420 clientes, 4,10 y 6,77 %. |
| `GET /salud` | 200; base disponible, esquema estrella, 6 tablas. |
| Render Chrome headless 1440 px | 6 gráficos dibujados, 7 lecturas y tabla de vendedores; `#aviso-error` oculto; consola sin errores ni advertencias. |
| Render CDP móvil 390 px ×2 | `scrollWidth` = `clientWidth` = 390, sin scroll horizontal; mismos KPI y gráficos. |
| Filtro 2018 + SP | R$ 2.975.757,23; 23.741 pedidos; R$ 125,34; 23.184 clientes; 4,20; 5,00 %; lecturas coherentes. |
| Filtro 2016 + AC | 200 con ceros: «Sin pedidos para el filtro seleccionado...», «Sin datos para este filtro.» y advertencias visibles. |

**Decisiones e incidencias**
- Chart.js 4 por CDN (`https://cdn.jsdelivr.net/npm/chart.js`) con `animation: false`; eje de categorías sin inversión para que la mayor quede arriba; Pareto con barras horizontales y línea de acumulado en `x2` (0-100 %); entregas con días en barras y % de tardías en línea sobre `y2`.
- La leyenda del anillo de pagos es HTML propia (`tipo · porcentaje`, con pedidos en `title`) para evitar el error de configuración de la leyenda de Chart.js y conservar accesibilidad.
- Se añadió `<link rel="icon" href="data:,">` para eliminar el 404 de `favicon.ico` que registraba el servidor.
- Instrumentación temporal de diagnóstico (`data-stack`, `data-fallo`, `data-medidas`) retirada; no queda código de depuración ni `console.log`.
- Arranque con `iniciar_tablero.bat` (usa `uv run`, espera 3 s y abre `http://localhost:5000` en el navegador). No se usó `pip`.

**Archivos escritos**
`tablero/app/views/templates/base.html`, `index.html`, `error.html`; `tablero/app/static/css/estilos.css`; `tablero/app/static/js/tablero.js` y `graficos.js`; `iniciar_tablero.bat` en la raíz.

**Servidor**
Queda corriendo en `http://localhost:5000` (proceso `python tablero/iniciar_local.py`, PID 9536). Se detiene cerrando la ventana donde corre o terminando ese proceso; se vuelve a iniciar con doble clic en `iniciar_tablero.bat`.

**Siguiente paso:** desplegar el tablero en Vercel con Root Directory `tablero` (operación de publicación, sin cambios de código del frontend).
