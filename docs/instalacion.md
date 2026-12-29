# Instalación y funcionamiento técnico

[Volver a la presentación del producto](../README.md)

Servidor FastAPI para consultar porciones y productos, importar planes PDF y
preparar y guardar recetas desde un asistente compatible con MCP. Usa Streamable HTTP sin sesiones en `/mcp`.

Pide «¿Qué puede hacer Nutrition MCP? Muéstrame la guía» para explorar las
herramientas por categoría y ver ejemplos. [Referencia de herramientas y rutas HTTP](mcp.md)

El servidor usa MCP estándar. La conexión probada de punta a punta es la de ChatGPT, y los adjuntos solo funcionan ahí por ahora. [Compatibilidad](mcp.md#compatibilidad)

OpenAI documenta el soporte completo de MCP para ChatGPT Business y Enterprise/Edu en la web. La disponibilidad de servidores personalizados depende de la cuenta y de los permisos del espacio de trabajo. MCP Inspector permite probar el servidor localmente. [Disponibilidad oficial de MCP en ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

## Instalar y ejecutar

Desde la raíz del repositorio, con Python 3.12:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

Usa un solo proceso de Uvicorn para que `/fruits` y la herramienta compartan la misma memoria. Al reiniciar el servidor, la lista se borra. Se usa `mcp==1.30.0`, la versión estable de la rama del SDK oficial que conserva `FastMCP`. [Notas de la versión](https://github.com/modelcontextprotocol/python-sdk/releases/tag/v1.30.0)

En otra terminal puedes consultar el estado inicial:

```bash
curl -fsS http://127.0.0.1:8000/health
# {"status":"ok"}
curl -fsS http://127.0.0.1:8000/fruits
# {"success":false,"fruits":[],"count":0}
```

## Probar con MCP Inspector

Para estos comandos usa Node.js compatible con MCP Inspector 2.17.0, por ejemplo Node.js 26.12.1 o posterior de la rama 26. Deja Uvicorn en ejecución. [Documentación de MCP Inspector](https://github.com/modelcontextprotocol/inspector)

Lista las herramientas MCP y llama a `receive_fruits` por Streamable HTTP:

```bash
npx --yes @modelcontextprotocol/inspector@2.17.0 --cli http://127.0.0.1:8000/mcp \
  --transport http --method tools/list

npx --yes @modelcontextprotocol/inspector@2.17.0 --cli http://127.0.0.1:8000/mcp \
  --transport http --method tools/call --tool-name receive_fruits \
  --tool-args-json '{"fruits":["Manzana","Banano","Pera"]}'
```

El resultado MCP incluye este objeto en `structuredContent`. La terminal de Uvicorn muestra `Frutas recibidas: ['Manzana', 'Banano', 'Pera']` y `curl -fsS http://127.0.0.1:8000/fruits` devuelve el mismo objeto:

```json
{
  "success": true,
  "fruits": ["Manzana", "Banano", "Pera"],
  "count": 3
}
```

## Banco de porciones

El banco usa SQLite con los datos de *Listas de Porciones*, versión 1.6. Uvicorn crea `portion_bank/data/portions.sqlite3` al arrancar. También se puede crear desde la raíz con `python -m portion_bank.catalog`. La variable `PORTION_BANK_DB_PATH` permite elegir otra ubicación.

El catálogo contiene 195 entradas de las 14 secciones de la guía. Conserva la medida casera, la cantidad en crudo o cocido, las unidades, las notas y la página de origen. El PDF de referencia se conserva localmente en `portion_bank/sources/`.

- `search_portion_bank` busca por nombre y permite filtrar por grupo o sección. Por ejemplo, `{"query":"pechuga de pollo"}` devuelve 40 g crudos o 30 g cocidos por porción, con el perfil de referencia de proteína magra. La respuesta incluye `next_offset` para consultar la página siguiente con `offset`.
- `get_portion_exchange_graph` devuelve los nodos y las flechas de la guía, con la diferencia en kcal de cada intercambio. Cada nodo conserva sus grupos y cantidades de porciones.

Los macros y las kcal registradas corresponden a los perfiles de grupo de la guía. Los campos sin un valor explícito quedan como `null`. Las equivalencias de alimentos fiesteros conservan sus kcal declaradas y sus equivalencias en carbohidratos por separado.

### Guía de cambios según sus calorías

Las flechas reproducen la dirección de la guía. Los cambios son aproximados y pueden variar la distribución de macros.

```mermaid
flowchart LR
    A["3 proteínas magras · 135 kcal"] -->|+25 kcal| B["2 carbohidratos · 160 kcal"]
    B -->|0 kcal| C["1 lácteo + 1 fruta · 160 kcal"]
    C -->|-10 kcal| D["2 proteínas medias · 150 kcal"]
    D -->|+30 kcal| E["1 porción de frutos secos · 180 kcal"]
    E -->|-45 kcal| A
```

```mermaid
flowchart LR
    F["2 grasas · 90 kcal"] -->|-10 kcal| G["1 carbohidrato · 80 kcal"]
    G -->|+10 kcal| H["2 proteínas magras · 90 kcal"]
    H -->|0 kcal| I["0,5 porciones de frutos secos · 90 kcal"]
    I -->|+10 kcal| J["1 lácteo · 100 kcal"]
    J -->|-10 kcal| F
```

## Banco de productos

El banco guarda productos y etiquetas en el mismo archivo SQLite. Cada producto puede vincularse a un grupo del banco de porciones. Los cálculos de producto usan los valores de su etiqueta.

- `scan_product_label` lee una foto JPEG, PNG o WebP con OCR local y muestra las cantidades, la ración, sus unidades y cualquier duda. El escaneo deja la base intacta.
- `register_scanned_product_label` guarda la lectura después de que la persona la revise, confirme que quiere guardarla e indique el producto. Envía el mismo adjunto, `scan_fingerprint` y `user_confirmed_registration: true`. La herramienta repite el escaneo y verifica la huella. Repetir los mismos bytes devuelve el registro existente.
- `prepare_product_label` crea un borrador con la foto transcrita y muestra una tarjeta en el chat con la foto y los valores. El producto se guarda cuando la persona pulsa **Aprobar**, con sus correcciones. La tarjeta también permite cancelar y avisa si las kcal difieren de los macros.
- `search_products` encuentra productos por nombre o marca y devuelve su `product_id`.
- `get_product_nutrition` muestra la etiqueta registrada y, si recibe una cantidad y unidad, escala los nutrientes para esa cantidad. Admite `g`, `ml` y `serving`. Usa `panel_id` cuando hay varias preparaciones impresas.

El esquema sigue las bases de declaración del RTCA 67.01.60:10 por ración, 100 g o 100 mL. Conserva kJ y kcal declaradas, los gramos de macronutrientes, el sodio y otros nutrientes con sus unidades, y los porcentajes de valor diario cuando aparecen. Las etiquetas pueden indicar su propio valor diario de referencia. [RTCA, secciones 5.1 y 5.2](https://www.comex.go.cr/media/3532/330_resolucion-no-277-2011.pdf)

Para el OCR, instala Tesseract con inglés (`eng`) y español (`spa`). En macOS se pueden instalar ambos con `brew install tesseract tesseract-lang`. En Debian o Ubuntu, instala `tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa`. Verifica los idiomas con `tesseract --list-langs`. Adjunta una foto nítida y recortada a un solo panel. Revisa las cantidades en la foto antes de confirmar. Una lectura parcial conserva los datos legibles y señala los que faltan. Si el panel tiene varias columnas o necesitas corregir un dato, usa la tarjeta de `prepare_product_label`.

Después de actualizar las herramientas del plugin, adjunta una foto en ChatGPT y escribe «Registra en Nutrition MCP una etiqueta nutricional nueva para Yogurt Griego Vainilla Member’s Selection de 907 g. Usa esta foto». Compara la tarjeta con la etiqueta, corrige lo necesario y pulsa **Aprobar**. Las consultas sobre recetas o cálculos usan el banco en modo de lectura. [Archivos como entrada de herramientas MCP](https://developers.openai.com/plugins/reference#define-file-inputs)

Una base nueva empieza con el banco de productos vacío. En `product_bank/examples/pricesmart_98942.json` queda la transcripción de referencia del Yogurt Griego Vainilla Member's Selection de 907 g. Su etiqueta declara 120 kcal, 16 g de carbohidratos y 14 g de proteína por 170 g. [Ficha de PriceSmart](https://www.pricesmart.com/en-cr/product/members-selection-vanilla-greek-yogurt-907-g-2-lb-98942/98942)

## Importar y consultar planes PDF

Instala Poppler para que el servidor pueda extraer texto por página. En macOS, usa `brew install poppler`. En Debian o Ubuntu, instala `poppler-utils`.

- `read_meal_plan_pdf` lee el adjunto y devuelve el texto por página, los grupos de porciones y, para el formato admitido, una vista previa estructurada que calcula el servidor. La vista previa incluye el número de plan, el SHA-256 y un `confirmation_token` asociado al archivo y a los datos revisados. Todavía no se guarda nada.
- `import_meal_plan_pdf` recibe el mismo adjunto, el número, el SHA-256 y el token de la vista previa, junto con `user_requested_import: true` después de confirmar. Verifica el archivo y los datos antes de guardar en una transacción el PDF original y una revisión del plan. Si cambia el archivo o la vista previa, vuelve a revisar y confirmar. Si reinicias el servidor, vuelve a preparar la vista previa. Repetir el mismo PDF devuelve la revisión existente. Los archivos personales y la base local están excluidos de Git.
- `get_meal_plan_targets` devuelve los datos guardados. Puede filtrar por `plan_number`, `revision` y `meal_type`. Si omites el número, devuelve el mayor número de plan.

El formato automático admite PDFs con texto seleccionable y una tabla con las columnas **Tiempo de comida**, **Horario**, **Porciones** y **Kcal**. Repite los encabezados en cada página que continúe la tabla. Usa una línea por comida, hora de 24 horas y entradas de porción como `Lácteo: 1; Fruta: 1/2; Vegetales: libre`. También admite encabezado `Plan de alimentación 42`, `Objetivo: ...`, `Meta diaria: 1700-1900 kcal`, metas por tipo de día y una sección **Opciones de menú** con filas como `Almuerzo | Opción 1 | Pollo con arroz`. Las celdas dudosas quedan señaladas en la vista previa.

Para un PDF escaneado o una tabla que el servidor no pueda estructurar, la lectura devuelve `needs_transcription`. Revisa visualmente el adjunto, aporta la transcripción con sus páginas y vuelve a llamar a `read_meal_plan_pdf` con ella para preparar la vista previa. Si confirmas, el guardado debe recibir esa misma transcripción.

Cada comida devuelve `declared_kcal` del PDF y `calculated_kcal` a partir de las porciones cuantificadas. Las porciones libres quedan sin cantidad y se excluyen de la suma. `kcal` usa el valor declarado cuando existe y `kcal_source` indica su origen. `calculation_incomplete` en una comida señala que el cálculo a partir de porciones está pendiente o es un subtotal. `day.kcal` suma las cifras elegidas y `day.calculated_kcal` suma los cálculos por porciones. Los indicadores `day.calculation_incomplete` y `day.calculated_kcal_incomplete` señalan si esas sumas son parciales. El objetivo diario del PDF queda en `plan`. Si solo hay objetivos para distintos tipos de día, se guardan por tipo y se usan sus extremos para devolver el rango de ingresos.

Tras iniciar el servidor y actualizar las herramientas del plugin, adjunta el PDF en ChatGPT y pide «Revisa este plan y muestra su vista previa». Confirma en un segundo mensaje si quieres guardarla y aprueba la acción de escritura que ChatGPT muestre. Mantén activa la confirmación de esta herramienta. Luego puedes pedir un almuerzo con las porciones del plan y el origen de sus kcal. [Actualizar herramientas del plugin](https://developers.openai.com/plugins/deploy/connect-chatgpt#refresh-metadata) y [Confirmaciones en servidores MCP personalizados](https://developers.openai.com/api/docs/guides/custom-mcp-server)

La prueba usa el PDF ficticio de dos páginas en `tests/fixtures/plan_ficticio.pdf`, una descarga simulada y una base SQLite temporal. Para ejecutarla, usa `python -m unittest discover -s tests -p 'test_meal_plan_pdf.py'` con Poppler instalado.

## Banco de recetas

- `preview_recipe` reúne una lista de ingredientes de ambos bancos y calcula los nutrientes por receta y por ración. El asistente propone el nombre y los pasos de preparación según lo que pidas. Cada ingrediente usa el `id` de `search_portion_bank` como `portion_id` o el `product_id` de `search_products`.
- Para alimentos de la guía, indica `portion`, `g` o `ml`. Si la guía distingue dos pesos en la misma unidad, indica `raw` o `cooked`. Para productos, indica `serving`, `g` o `ml`. Usa `panel_id` cuando la etiqueta tenga varias preparaciones.
- Con `target_kcal_per_serving`, `preview_recipe` ajusta los g o ml hasta que la ración dé la meta en kcal enteras. Cada ingrediente incluye su operación y `energy_check` comprueba la suma. [Cómo se calculan las kcal](mcp.md#cómo-se-calculan-las-kcal)
- `save_recipe` usa el `draft` que devuelve la vista previa y su `preview_sha256`. Requiere que pidas guardarlo. Una segunda llamada con el mismo borrador devuelve la receta existente. Si cambian sus datos, la herramienta pide una nueva vista previa.
- `search_recipes` localiza recetas guardadas por nombre. `get_recipe` devuelve los pasos y las cantidades y permite ajustarlas a otro número de raciones con `servings`. La receta guardada conserva los valores de la guía o de la etiqueta usados al guardarla.

La receta distingue los nutrientes estimados y los subtotales. Cuando falta un valor o la etiqueta solo indica un máximo, ese ingrediente no se suma para ese nutriente. Su valor original sigue visible junto con la página de la guía o el panel y la revisión de la etiqueta.

Puedes pedir «Genera un tazón de banano con este yogur de mi banco para dos personas. Muestra cantidades y kcal por ración». Si quieres conservarlo, pide guardar ese borrador. Después podrás pedir «Busca mi tazón de banano y escálalo para cuatro personas».

## Conectar un asistente

El servidor escucha en `http://127.0.0.1:8000/mcp`, sin autenticación. Un cliente MCP con Streamable HTTP que corra en la misma máquina puede usar esa dirección. Un asistente en la nube necesita un túnel o una dirección HTTPS. Protege el acceso antes de publicarla, porque cualquiera que la conozca podría leer y modificar tus datos.

### ChatGPT con Secure MCP Tunnel

1. En un espacio de trabajo compatible, verifica que tienes permiso para crear plugins con MCP. Crea un túnel en la organización de OpenAI Platform y asócialo al espacio de trabajo de ChatGPT. Crear el túnel requiere `Tunnels Read` y `Manage`. Ejecutar el cliente y seleccionar el túnel requiere `Tunnels Read` y `Use`. [Configuración de túneles](https://platform.openai.com/settings/organization/tunnels)
2. Descarga `tunnel-client` para tu sistema y ponlo en el `PATH`. Ejecútalo en la misma máquina que Uvicorn. Necesitas una clave de runtime con permisos para usar el túnel. La clave autentica al cliente del túnel ante OpenAI. El servidor MCP local funciona sin autenticación. [Descargas de tunnel-client](https://github.com/openai/tunnel-client/releases/latest)
3. Con Uvicorn en ejecución, sustituye `tunnel_...` por tu ID de túnel. En Bash o Zsh, `read -rs` espera a que introduzcas la clave y pulses Enter sin mostrarla en pantalla.

   ```bash
   read -rs CONTROL_PLANE_API_KEY
   export CONTROL_PLANE_API_KEY

   tunnel-client init --sample sample_mcp_remote_no_auth \
     --profile nutrition-mcp --tunnel-id tunnel_... \
     --mcp-server-url http://127.0.0.1:8000/mcp
   tunnel-client doctor --profile nutrition-mcp --explain
   tunnel-client run --profile nutrition-mcp
   ```

4. Con el cliente del túnel en ejecución, abre Plugins en ChatGPT web y elige **+** → **Add custom MCP server**. Escribe `Nutrition MCP`, elige **Tunnel** en **Connection**, selecciona tu túnel y elige **No authentication**. Crea e instala el plugin y comprueba que aparezca `receive_fruits`. [Plugins de ChatGPT](https://chatgpt.com/plugins)
5. En un chat, selecciona `@Nutrition MCP` y escribe «Usa la herramienta `receive_fruits` con `fruits` igual a `["Kiwi", "Mango"]`». Confirma la acción si ChatGPT lo solicita. Comprueba la salida de Uvicorn y consulta `/fruits`. Debe mostrar la nueva lista con `count: 2`.

La prueba de punta a punta con ChatGPT web envió `['Pitahaya', 'Maracuyá', 'Guanábana']` a través del túnel. Una consulta independiente a `GET /fruits` devolvió HTTP 200 y confirmó la misma lista con `success: true` y `count: 3`.

#### Si ChatGPT devuelve HTTP 429 al conectar

Si aparece `MCP SSE probe returned 429`, comprueba primero que la clave de runtime de `CONTROL_PLANE_API_KEY` siga vigente y tenga permisos `Tunnels Read` y `Tunnels Use` en la organización del túnel. El código 429 por sí solo no identifica la causa. [Claves de OpenAI Platform](https://platform.openai.com/settings/organization/api-keys)

Si la clave venció, reemplázala en tu `.env` local si la guardas ahí y carga la nueva clave en la terminal desde la que ejecutas `tunnel-client`. Reinicia el cliente y vuelve a hacer una consulta de solo lectura desde ChatGPT, por ejemplo una búsqueda en el banco de porciones. `tunnel-client doctor` puede detectar la variable aunque la clave haya vencido. La consulta desde ChatGPT verifica el recorrido completo.

[Guía oficial de Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
