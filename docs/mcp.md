# Herramientas de Nutrition MCP

Selecciona **Nutrition MCP** en tu asistente y describe la consulta en lenguaje natural.
Adjunta la foto o el PDF en el mismo mensaje cuando corresponda. Revisa la vista
previa y confirma explícitamente si quieres guardar un plan, una etiqueta o una
receta. El asistente conserva los identificadores y las huellas de la vista previa
para completar el guardado.

## Ayuda en el chat

Pide «¿Qué puede hacer Nutrition MCP? Muéstrame la guía». La herramienta de
solo lectura `get_nutrition_help` devuelve todas las capacidades registradas,
sus argumentos y ejemplos de uso.

En clientes compatibles con MCP Apps, la ayuda se muestra como una tarjeta
interactiva dentro del chat. Puedes buscar por nombre o función, filtrar por
categoría y abrir una herramienta para ver su ejemplo. La misma información
está disponible como resultado de la herramienta para clientes de texto.
Después de actualizar el servidor, refresca las herramientas en tu asistente
para descubrir la guía. En ChatGPT, sigue los pasos para
[actualizar las herramientas del plugin](https://developers.openai.com/plugins/deploy/connect-chatgpt#refresh-metadata).

## Compatibilidad

Las herramientas usan MCP estándar por Streamable HTTP y las tarjetas siguen MCP
Apps. Los adjuntos dependen hoy de ChatGPT: las herramientas que reciben una foto
o un PDF declaran `openai/fileParams` y solo descargan archivos de los dominios de
ChatGPT. Para aceptar adjuntos de otro asistente hay que agregar su forma de
entregar archivos en `product_bank/label_image.py`, `product_bank/review.py` y
`meal_plans/pdf_import.py`.

## Porciones e intercambios

| Herramienta | Uso | Ejemplo en el chat |
| --- | --- | --- |
| `search_portion_bank` | Busca alimentos por nombre o grupo y devuelve medidas de la guía. | «¿Cuánto pesa una porción de pechuga de pollo en crudo y cocida?» |
| `get_portion_exchange_graph` | Consulta equivalencias aproximadas y la diferencia en kcal de cada intercambio. | «¿Qué intercambios permite la guía para una porción de carbohidrato?» |

## Productos y etiquetas

| Herramienta | Uso | Ejemplo en el chat |
| --- | --- | --- |
| `search_products` | Busca productos guardados por nombre, marca, presentación o código de barras. | «Busca los yogures que tengo registrados». |
| `get_product_nutrition` | Consulta una etiqueta guardada o calcula nutrientes para `g`, `ml` o `serving`. | «Según la etiqueta de mi yogur, ¿cuántas kcal hay en 85 g?» |
| `scan_product_label` | Lee una foto adjunta JPEG, PNG o WebP y muestra una vista previa y los datos dudosos. | «Escanea esta etiqueta y muéstrame qué se lee». |
| `register_scanned_product_label` | Guarda el escaneo revisado con la misma foto, su huella, la identidad del producto y tu confirmación explícita. | Después de revisar, «Sí, registra esta lectura como [nombre del producto]». |
| `prepare_product_label` | Muestra una transcripción en una tarjeta para corregirla, aprobarla o cancelarla. Guarda solo al pulsar **Aprobar**. | «Registra la etiqueta de esta foto como [nombre del producto]». |

La tarjeta usa `review_product_label` para consultar, aprobar o cancelar el borrador. Esa herramienta se declara visible solo para la tarjeta.

## Planes PDF

| Herramienta | Uso | Ejemplo en el chat |
| --- | --- | --- |
| `read_meal_plan_pdf` | Lee el adjunto y prepara una vista previa. Estructura las tablas del formato admitido y señala lo que requiere revisión. | «Revisa este PDF y muéstrame horarios, porciones, kcal y dudas». |
| `import_meal_plan_pdf` | Guarda la vista previa confirmada con el mismo PDF, su SHA-256, el número de plan y el token de confirmación. | Después de revisar, «Sí, guarda la vista previa de este plan». |
| `get_meal_plan_targets` | Consulta un plan guardado y permite filtrar por número, revisión y tiempo de comida. | «Muéstrame las porciones y el origen de las kcal del almuerzo del Plan 14». |

## Recetas

| Herramienta | Uso | Ejemplo en el chat |
| --- | --- | --- |
| `preview_recipe` | Combina alimentos de la guía y productos registrados para calcular un borrador en g y ml. Con `target_kcal_per_serving` ajusta las cantidades hasta dar esa meta. | «Tengo 355 kcal para la merienda. Arma un yogur griego con frutas». |
| `save_recipe` | Guarda el borrador revisado con su huella y tu solicitud explícita. | Después de revisar, «Guarda ese tazón en mi banco de recetas». |
| `search_recipes` | Busca recetas guardadas por nombre. | «Busca mi receta de tazón de banano». |
| `get_recipe` | Consulta la receta guardada y permite ajustar sus cantidades a otro número de raciones. | «Muéstrame el tazón guardado para cuatro personas». |

### Cómo se calculan las kcal

El servidor hace el cálculo. El asistente elige los ingredientes y muestra el resultado.
`preview_recipe`, `save_recipe` y `get_recipe` devuelven JSON con un esquema declarado:

| Campo | Contenido |
| --- | --- |
| `ingredients[].reference` | Página de la guía, o etiqueta y panel del producto. |
| `ingredients[].calculation` | Dato de la fuente, cantidad usada y operación, por ejemplo `120 kcal ÷ 170 g × 333 g = 235.06 kcal`. |
| `energy_check` | Suma de esas operaciones, kcal enteras por ración e ingredientes sin contar en `not_counted`. |

Si la cuenta de un ingrediente no coincide con su fuente, o la suma no coincide con el
total, la herramienta devuelve un error. Los mismos datos producen siempre el mismo
resultado y el mismo `preview_sha256`.

Los sólidos se devuelven en `g` y los líquidos en `ml`. La guía pesa la leche, la leche
de coco y los aceites en gramos, así que se convierten según su medida casera: 1 taza =
250 ml, 1 cucharada = 15 ml y 1 cucharadita = 5 ml. Los alimentos sin peso en la guía,
como los vegetales, quedan en `portion`.

La meta se cumple en kcal enteras. Los ingredientes enviados en porciones se mantienen y
se ajustan los enviados en `g` o `ml`, con gramos enteros cuando es posible. Si la receta
necesita menos de la mitad o más del doble de esas cantidades, o falta un valor de kcal,
la herramienta pide cambiarla.

## Diagnóstico

| Herramienta | Uso | Ejemplo en el chat |
| --- | --- | --- |
| `receive_fruits` | Comprueba la conexión enviando una lista de frutas. Reemplaza la última lista en memoria. | «Prueba la conexión con las frutas kiwi y mango». |

## Rutas HTTP

| Ruta | Uso |
| --- | --- |
| `POST /mcp` | Recibe mensajes JSON-RPC por Streamable HTTP. Descubre herramientas con `tools/list` y ejecútalas con `tools/call`. |
| `GET /health` | Devuelve el estado del servidor FastAPI. |
| `GET /fruits` | Devuelve el resultado de la prueba de frutas de la instancia en ejecución. |
| `GET /docs`, `GET /redoc`, `GET /openapi.json` | Exponen la documentación HTTP de FastAPI. El esquema de cada herramienta MCP se obtiene con `tools/list`. |

Para instalar el servidor, usar MCP Inspector o diagnosticar el túnel, consulta
la [guía de instalación](instalacion.md).
