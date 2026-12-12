# Interfaz y API local

## Docker Compose

Requisitos: Docker y Docker Compose, conexión a Internet para construir la
imagen y descargar Jina en la primera predicción, y varios GB de RAM y espacio
libre para las dependencias y el modelo. No se requieren NVIDIA ni Ollama.
Desde la raíz del repositorio:

```bash
docker compose up --build
```

Abre la [interfaz](http://localhost:8001), la [documentación de la API](http://localhost:8001/docs)
o el [endpoint de salud](http://localhost:8001/api/v1/health). La comprobación
de salud indica que el servidor responde; el predictor se carga al solicitar
la primera predicción. Una respuesta neural incluye `"predictor": "neural"`;
si la carga o inferencia falla, la API devuelve 503 y el detalle aparece en los
registros, sin recurrir a las reglas heurísticas.

```bash
docker compose logs -f
docker compose down
```

Para reconstruir sin caché de capas:

```bash
docker compose build --no-cache
docker compose up
```

El volumen `huggingface_cache`, montado en `/app/.cache/huggingface` y
configurado mediante `HF_HOME`, conserva las descargas al recrear el contenedor
y después de `docker compose down`. `docker compose down -v` elimina el volumen.
La primera predicción puede tardar por la descarga; en CPU, incluso con la
caché, la carga y cada inferencia pueden ser lentas. Las ejecuciones posteriores
pueden reutilizar los archivos almacenados.

Compose fija `PDP_PREDICTOR=neural`. El directorio de artefactos puede cambiarse
con `PDP_MODEL_DIR` en el entorno del servicio; debe contener `modelo.pt` y
`scaler.joblib` compatibles. Por defecto se usa el modelo n6000 incluido.
No se necesitan credenciales de Hugging Face para el modelo público.

La política predeterminada es `argmax`. Para probar los umbrales ajustados:

```bash
PDP_DECISION_POLICY=threshold docker compose up -d
```

Para volver a la política original, ejecuta `PDP_DECISION_POLICY=argmax docker compose up -d`.
El ajuste divide cada probabilidad original por su umbral y elige el mayor
cociente. `confidence` sigue siendo la probabilidad original de la clase elegida,
no calibrada. Los umbrales no demostraron una mejora concluyente en la muestra
de evaluación; consulta `modeling/results/threshold_tuning/report.md` antes de
usarlos. La configuración se valida contra el hash del checkpoint.

Ollama es opcional. Compose expone `OLLAMA_HOST`, configurable desde el entorno
del host, con el valor predeterminado `http://host.docker.internal:11434` y un
mapeo host-gateway para Linux. Los módulos de experimentación que reciben un
parámetro `host` deben configurarse explícitamente con ese valor; la API de
predicción no los utiliza ni inicia o descarga modelos de Ollama.

## Entorno Python local

Desde la raíz del repositorio, instala el entorno para CPU una sola vez.

```bash
uv venv --python 3.12 modeling/.venv
uv pip install --python modeling/.venv/bin/python -r backend/requirements-neural.txt --torch-backend cpu
```

Inicia la aplicación con `./backend/run_neural.sh` y abre [la interfaz](http://127.0.0.1:8000/).
FastAPI sirve el frontend y recibe las solicitudes en `POST /api/v1/predict`.
La primera predicción descarga Jina desde Hugging Face si falta en la caché.
El script usa `modeling/.cache/huggingface` salvo que ya hayas definido `HF_HOME`.

El modelo n6000 clasifica problemas según etiquetas de TACO. En este modo,
`confidence` es la probabilidad asignada a la clase y `estimated_success_rate`
es nulo. Un fallo de inferencia devuelve HTTP 503.

Para usar solo las reglas provisionales, instala `backend/requirements.txt`
y ejecuta `python -m uvicorn backend.main:app` sin definir `PDP_PREDICTOR`.
