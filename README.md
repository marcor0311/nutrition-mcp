# Nutrition MCP

Prueba de concepto para enviar una lista de frutas desde un cliente MCP a FastAPI.
El servidor usa Streamable HTTP sin sesiones y responde en JSON en `/mcp`.
La herramienta `receive_fruits` imprime la lista en la consola y reemplaza la última lista guardada en memoria.
El banco de porciones permite consultar el catálogo de AlimentaFit y su guía de intercambios por calorías.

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
- `import_product_label` guarda una foto transcrita cuando la persona solicita explícitamente registrar la etiqueta e indica el nombre del producto. La herramienta requiere `user_requested_registration: true`, el nombre y la foto. Una segunda llamada con el mismo archivo devuelve el registro existente.
- `search_products` encuentra productos por nombre o marca y devuelve su `product_id`.
- `get_product_nutrition` muestra la etiqueta registrada y, si recibe una cantidad y unidad, escala los nutrientes para esa cantidad. Admite `g`, `ml` y `serving`. Usa `panel_id` cuando hay varias preparaciones impresas.

El esquema sigue las bases de declaración del RTCA 67.01.60:10 por ración, 100 g o 100 mL. Conserva kJ y kcal declaradas, los gramos de macronutrientes, el sodio y otros nutrientes con sus unidades, y los porcentajes de valor diario cuando aparecen. Las etiquetas pueden indicar su propio valor diario de referencia. [RTCA, secciones 5.1 y 5.2](https://www.comex.go.cr/media/3532/330_resolucion-no-277-2011.pdf)

Para el OCR, instala Tesseract con inglés (`eng`) y español (`spa`). En macOS se pueden instalar ambos con `brew install tesseract tesseract-lang`. En Debian o Ubuntu, instala `tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa`. Verifica los idiomas con `tesseract --list-langs`. Adjunta una foto nítida y recortada a un solo panel. Revisa las cantidades en la foto antes de confirmar. Una lectura parcial conserva los datos legibles y señala los que faltan. Si el panel tiene varias columnas o necesitas corregir un dato, usa la transcripción explícita con `import_product_label`.

Después de actualizar las herramientas del plugin, adjunta una foto en ChatGPT y escribe «Registra en Nutrition MCP una etiqueta nutricional nueva para Yogurt Griego Vainilla Member’s Selection de 907 g. Usa esta foto y muéstrame qué guardaste». Las consultas sobre recetas o cálculos usan el banco en modo de lectura. [Archivos como entrada de herramientas MCP](https://developers.openai.com/plugins/reference#define-file-inputs)

Una base nueva empieza con el banco de productos vacío. En `product_bank/examples/pricesmart_98942.json` queda la transcripción de referencia del Yogurt Griego Vainilla Member's Selection de 907 g. Su etiqueta declara 120 kcal, 16 g de carbohidratos y 14 g de proteína por 170 g. [Ficha de PriceSmart](https://www.pricesmart.com/en-cr/product/members-selection-vanilla-greek-yogurt-907-g-2-lb-98942/98942)

## Importar y consultar planes PDF

Instala Poppler para que el servidor pueda extraer texto por página. En macOS, usa `brew install poppler`. En Debian o Ubuntu, instala `poppler-utils`.

- `read_meal_plan_pdf` lee el adjunto de ChatGPT y devuelve el texto por página y los grupos de porciones disponibles. ChatGPT puede consultar el adjunto visualmente si una página es escaneada o si el texto pierde parte del formato.
- `import_meal_plan_pdf` requiere una solicitud explícita de importación. Guarda en una transacción el PDF original, una revisión del plan, las metas diarias, los horarios, las porciones, las alternativas y los datos ambiguos o ilegibles. Repetir el mismo PDF devuelve la revisión existente. Los PDFs y la base local están excluidos de Git.
- `get_meal_plan_targets` devuelve los datos guardados. Puede filtrar por `plan_number`, `revision` y `meal_type`. Si omites el número, devuelve el mayor número de plan.

Cada comida devuelve `declared_kcal` del PDF y `calculated_kcal` a partir de las porciones cuantificadas. Las porciones libres quedan sin cantidad y se excluyen de la suma. `kcal` usa el valor declarado cuando existe y `kcal_source` indica su origen. `calculation_incomplete` en una comida señala que el cálculo a partir de porciones está pendiente o es un subtotal. `day.kcal` suma las cifras elegidas y `day.calculated_kcal` suma los cálculos por porciones. Los indicadores `day.calculation_incomplete` y `day.calculated_kcal_incomplete` señalan si esas sumas son parciales. El objetivo diario del PDF queda en `plan`. Si solo hay objetivos para distintos tipos de día, se guardan por tipo y se usan sus extremos para devolver el rango de ingresos.

Tras iniciar el servidor y actualizar las herramientas del plugin en ChatGPT, adjunta el PDF en un chat con Nutrition MCP y escribe «Importa el Plan 14 adjunto. Muéstrame sus horarios, porciones, kcal con su origen, alternativas de menú y cualquier duda del PDF». Luego pide «Genera un almuerzo para el Plan 14 con las porciones del banco y muestra las kcal del plan y las cantidades de la receta». [Actualizar herramientas del plugin](https://developers.openai.com/plugins/deploy/connect-chatgpt#refresh-metadata)

## Conectar a ChatGPT con Secure MCP Tunnel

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

### Si ChatGPT devuelve HTTP 429 al conectar

Si aparece `MCP SSE probe returned 429`, comprueba primero que la clave de runtime de `CONTROL_PLANE_API_KEY` siga vigente y tenga permisos `Tunnels Read` y `Tunnels Use` en la organización del túnel. El código 429 por sí solo no identifica la causa. [Claves de OpenAI Platform](https://platform.openai.com/settings/organization/api-keys)

Si la clave venció, reemplázala en tu `.env` local si la guardas ahí y carga la nueva clave en la terminal desde la que ejecutas `tunnel-client`. Reinicia el cliente y vuelve a hacer una consulta de solo lectura desde ChatGPT, por ejemplo una búsqueda en el banco de porciones. `tunnel-client doctor` puede detectar la variable aunque la clave haya vencido. La consulta desde ChatGPT verifica el recorrido completo.

[Guía oficial de Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
