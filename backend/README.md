# Interfaz y API local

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
