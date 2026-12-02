# Nutrition MCP

Prueba de concepto para enviar una lista de frutas desde un cliente MCP a FastAPI.
El servidor usa Streamable HTTP sin sesiones y responde en JSON en `/mcp`.
La herramienta `receive_fruits` imprime la lista en la consola y reemplaza la última lista guardada en memoria.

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

[Guía oficial de Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
