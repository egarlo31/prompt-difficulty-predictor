# Sandbox de evaluación y etiquetado

El flujo completo enlaza tareas preparadas con los tests reales de TACO,
ejecuta cada solución en un worker aislado (`DockerRunner` o `SubprocessRunner`
como respaldo local) y convierte los resultados en etiquetas de dificultad para
entrenar la red neuronal.

## Archivos y responsabilidades

- `contracts.py`: límites (`SandboxLimits`), resultado (`SandboxResult`) y protocolo `SandboxRunner`.
- `prepare.py`: convierte `responses.jsonl` en `sandbox_tasks.jsonl`.
- `test_specs.py`: unión `prompt_id → split/idx TACO`, extracción de `input_output`,
  detección de ambigüedad (`ambiguous_test_spec`), modalidad `stdin`/`function` y comparador de salidas.
- `docker_runner.py`: worker aislado `DockerRunner` (contenedor efímero sin red, raíz
  de solo lectura, capacidades eliminadas) y `SubprocessRunner` (respaldo local),
  además de `execute_sandbox_tasks` reanudable para generar `sandbox_results.jsonl`.
- `../data/label_difficulty.py`: genera el dataset supervisado con las clases
  `Easy`, `Medium`, `Hard` y `Cannot Solve` excluyendo tareas no evaluadas.

Una tarea incluye `task_id`, `prompt_id`, `response_id`, `language`, `code`,
`test_spec`, `limits` y `status`. `test_spec` comienza en null hasta ejecutar
`attach_test_specs` (o pasar `--raw-dir` al runner).
Un bloque Python extraído no implica que el código sea correcto ni seguro.
Las respuestas truncadas y ambiguas quedan marcadas y no deben ejecutarse.
Los enunciados que declaran "interactive problem" se marcan como
`requires_interactive_judge`: necesitan un juez interactivo y no entran al
dataset etiquetado.

## Ejecución paso a paso (secuencia completa)

Requisitos previos: Docker activo (`docker pull python:3.12-slim`), Ollama corriendo (`ollama serve` con el modelo descargado, ej. `ollama pull llama3.1:8b`) y los shards de TACO en `modeling/data/raw/TACO/`.

1. **Extraer los prompts** a `modeling/data/processed/prompts.jsonl`:

```bash
.venv-modeling/bin/python -m modeling.src.data.extract_prompts
```

2. **Generar respuestas con Ollama** (reanudable; usa un `--run-dir` nuevo si cambias de modelo):

```bash
.venv-modeling/bin/python -m modeling.src.evaluation.generate_responses \
  --input modeling/data/processed/prompts.jsonl \
  --run-dir modeling/experiments/runs/prod-llama31-01 \
  --model llama3.1:8b \
  --limit 50
```

3. **Preparar las tareas del sandbox** (`sandbox_tasks.jsonl`):

```bash
.venv-modeling/bin/python -c "from modeling.src.sandbox.prepare import prepare_sandbox_tasks; print(prepare_sandbox_tasks('modeling/experiments/runs/prod-llama31-01/responses.jsonl', 'modeling/experiments/runs/prod-llama31-01/sandbox_tasks.jsonl'))"
```

4. **Adjuntar tests reales de TACO y ejecutar en Docker** (reanudable):

```bash
.venv-modeling/bin/python -m modeling.src.sandbox.docker_runner \
  --tasks modeling/experiments/runs/prod-llama31-01/sandbox_tasks.jsonl \
  --results modeling/experiments/runs/prod-llama31-01/sandbox_results.jsonl \
  --raw-dir modeling/data/raw/TACO \
  --backend docker
```

5. **Generar el dataset etiquetado** (`Easy`, `Medium`, `Hard`, `Cannot Solve`):

```bash
.venv-modeling/bin/python -m modeling.src.data.label_difficulty \
  --run-dir modeling/experiments/runs/prod-llama31-01 \
  --output modeling/data/processed/labeled_prompts.jsonl \
  --summary modeling/results/labeling_summary.json
```

## Dónde ejecutarlo

Desarrollar el worker en `modeling/src/sandbox/` y ejecutar cada solución en
un contenedor Linux efímero dentro de una VM dedicada. Para el piloto local,
se puede usar una VM de Docker Desktop; para lotes, una VM Linux dedicada al
worker. Ollama permanece fuera del contenedor que ejecuta la solución.

El worker deberá fijar imagen por digest, usuario sin privilegios, red
inactiva, raíz de solo lectura, filesystem temporal acotado, capacidades
eliminadas y no-new-privileges. Debe aplicar CPU, memoria y procesos, matar el
contenedor al vencer el tiempo, limitar stdout/stderr y limpiar en finally.
No montar el repositorio completo, credenciales ni el socket Docker dentro
del contenedor. El límite de CPU no sustituye al límite de tiempo de pared.
El contenedor no es una garantía absoluta: para código no confiable se
mantiene además la frontera de una VM aislada, sin secretos.

Referencias oficiales:
- https://docs.docker.com/engine/security/
- https://docs.docker.com/engine/containers/resource_constraints/

Los resultados futuros se guardarán en `sandbox_results.jsonl`, enlazados por
`task_id`, con estado, salida, error, código de retorno y duración. Solo después
se calculan métricas de corrección o dificultad; las tareas pendientes no
cuentan como fallos de la solución.
