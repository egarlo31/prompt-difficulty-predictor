# Manual de usuario: Prompt Difficulty Predictor

## 1. Introducción

Prompt Difficulty Predictor clasifica enunciados de programación en cuatro niveles de dificultad. Ayuda a explorar cómo una red neuronal interpreta la dificultad de un problema de código; no ejecuta ni resuelve el código. El modelo actual aprendió etiquetas de dificultad del conjunto TACO, no resultados de resolución de Llama u otro modelo de lenguaje.

## 2. Requisitos

- macOS o Linux con Git, Docker y Docker Compose (`docker compose version`); también se necesita `curl`.
- Conexión a Internet para clonar, construir la imagen y descargar Jina la primera vez. El lanzador consulta Git al iniciar incluso si Jina ya está en caché.
- Varios GB de espacio libre y memoria para las dependencias y el modelo. No se ha medido un mínimo universal: depende del sistema, Docker y la longitud de los textos. La validación anterior usó Docker Desktop con aproximadamente 7.7 GiB de memoria asignada; no es una garantía de funcionamiento en todos los equipos.
- Docker debe estar iniciado. No es necesario instalar Python, PyTorch, Ollama ni controladores NVIDIA en el equipo anfitrión.

La ruta principal se probó en macOS con Docker Desktop; Linux está previsto, pero no se ha validado en esta sesión.

## 3. Instalación en macOS y Linux

1. Instala Git y Docker Desktop (macOS) o Docker Engine y el complemento Compose (Linux), siguiendo las instrucciones oficiales. Inicia Docker y verifica `git --version`, `docker compose version` y `docker info`.
2. Abre Terminal y descarga el repositorio:

   ```bash
   git clone https://github.com/egarlo31/prompt-difficulty-predictor.git
   cd prompt-difficulty-predictor
   ```

3. Revisa `install.sh` y `bin/predictor` con tu editor o `cat install.sh` y `cat bin/predictor`. Ejecuta:

   ```bash
   ./install.sh
   predictor --help
   ```

El instalador busca directorios escribibles ya incluidos en `PATH`, incluyendo `~/.local/bin`, `/opt/homebrew/bin` y `/usr/local/bin` cuando corresponda. Si solo hay disponible un directorio protegido, solicita `sudo` para instalar. Puedes elegir otro con `PDP_BIN_DIR=/ruta/escribible ./install.sh`. No modifica archivos de configuración del shell. Si informa que el destino no está en `PATH`, ejecuta la instrucción temporal que muestra o usa la ruta completa al comando; consulta la configuración de tu sistema si deseas una solución permanente.

## 4. Iniciar la aplicación

Abre Docker Desktop y espera a que termine de iniciar, o inicia el servicio Docker de tu distribución. Desde cualquier carpeta:

```bash
predictor
```

El lanzador verifica Docker y Git, clona o actualiza una copia administrada, construye la imagen si cambia la revisión y arranca el contenedor. La primera vez descarga el codificador Jina y puede tardar varios minutos. `[OK] Neural predictor ready` significa que se ejecutó una predicción neuronal real; `[OK] Docker container started` por sí solo no indica que el modelo esté listo. Se abre el navegador cuando es posible. Si no, abre <http://localhost:8001/>. La primera ejecución requiere conexión; el volumen Docker conserva la caché del modelo.

## 5. Usar la interfaz gráfica

1. Escribe o pega el enunciado en el cuadro central. Se aceptan descripciones, especificaciones y retos algorítmicos.
2. **Cargar Ejemplo** sustituye el texto por uno de cuatro ejemplos; cada pulsación avanza al siguiente y vuelve al primero al terminar.
3. Pulsa **Predecir Dificultad**. Durante la consulta el botón muestra «Analizando...» y se bloquean la edición y los botones de predicción y ejemplo.
4. El panel presenta la etiqueta, predictor, confianza, número de palabras y líneas, y una descripción. En modo neuronal no se muestra tasa de éxito porque la API devuelve ese campo vacío.
5. **Copiar Resultado** copia el texto mostrado cuando el navegador permite acceder al portapapeles. **Limpiar** borra el enunciado y el resultado. Estos botones aparecen junto al resultado; al modificar el texto se oculta el resultado anterior.
6. Un envío vacío muestra «Ingresa un prompt para evaluar». Si la API falla o agota el tiempo de 120 segundos, se muestra un mensaje; copiar queda deshabilitado en errores. El icono GitHub del pie abre el repositorio.

No fue posible obtener capturas automáticas porque el servicio de navegador no estuvo disponible. Hay instrucciones para capturar la interfaz real en [images/README.md](images/README.md).

## 6. Interpretar los resultados

- **Easy**: categoría de menor dificultad según las etiquetas TACO usadas.
- **Medium**: dificultad intermedia.
- **Hard**: agrupa las categorías TACO HARD y MEDIUM_HARD.
- **Cannot Solve**: nombre interno asignado a TACO VERY_HARD. **No demuestra que un LLM sea incapaz de resolver el problema.**

La confianza es el valor softmax original asignado por la red a la clase elegida. No está necesariamente calibrada y no es la probabilidad de que Llama resuelva el problema ni una garantía de acierto. La política predeterminada `argmax` elige el valor softmax mayor. La política experimental `threshold` divide cada valor por un umbral antes de elegir; la confianza mostrada sigue siendo el softmax original de la clase elegida, que puede no ser el mayor.

## 7. Ejemplos prácticos

Pega cualquiera de estos textos en el cuadro y pulsa **Predecir Dificultad**. Son ilustraciones sin clasificación garantizada:

- Básico: «Escribe una función que sume dos enteros».
- Intermedio: «Dado un arreglo y un valor objetivo, devuelve los índices de dos elementos cuya suma sea el objetivo».
- Avanzado: «Implementa un árbol de segmentos con actualización de rangos y consultas».
- Problema completo: «Dados N nodos y M aristas dirigidas con pesos no negativos, encuentra la distancia mínima del nodo 1 a cada nodo. Entrada: N M y después M líneas u v w. Salida: N distancias; usa -1 si no existe camino. Restricciones: 1 ≤ N ≤ 100000, 0 ≤ M ≤ 200000, 0 ≤ w ≤ 1000000. Ejemplo: 3 2; 1 2 5; 2 3 4. Salida: 0 5 9».
- Corto: «Ordena una lista».

Los textos cortos no representan bien los enunciados completos usados en TACO; la red puede clasificarlos como Easy incluso cuando describen temas complejos.

## 8. Referencia de comandos

| Comando | Acción |
|---|---|
| `predictor` / `predictor start` | Actualiza, inicia, comprueba la red y abre el navegador. |
| `predictor stop` | Detiene la aplicación administrada y conserva datos. |
| `predictor restart` | Detiene y vuelve a iniciar; consulta actualizaciones. |
| `predictor update` | Actualiza, construye si cambia la revisión e inicia sin abrir el navegador. |
| `predictor status` | Muestra el estado de los contenedores administrados. |
| `predictor logs` | Sigue los registros; sal con Ctrl+C. |
| `predictor uninstall` | Elimina contenedores administrados y el comando instalado; conserva datos. |
| `predictor uninstall --purge` | Solicita confirmación y elimina también la copia administrada limpia y su caché. |
| `predictor --help` | Muestra ayuda. |

## 9. Configuración avanzada

Prefija el comando con las variables deseadas. Usa los mismos valores al administrar una instalación concreta.

| Variable | Función |
|---|---|
| `PDP_PORT` | Puerto local; predeterminado 8001. |
| `PDP_DECISION_POLICY` | `argmax` o `threshold`. |
| `PDP_REPO_DIR` | Carpeta de la copia administrada. |
| `PDP_REPO_URL` | Origen Git compatible; por defecto el repositorio del proyecto. |
| `PDP_READY_TIMEOUT` | Límite de espera en segundos; predeterminado 900. |
| `PDP_BIN_DIR` | Destino del instalador, no del contenedor. |

Si el puerto está ocupado: `PDP_PORT=8002 predictor`. Para experimentar: `PDP_DECISION_POLICY=threshold predictor`. Argmax sigue siendo el valor predeterminado porque la mejora de F1 observada en evaluación fue pequeña e inconclusa; la política de umbrales redujo el recall de algunas clases.

## 10. Actualizar

`predictor update` descarga referencias y acepta únicamente avances rápidos; no hace reset. Si hay cambios locales o conflictos, se detiene para que los revises. Se construye la imagen cuando cambia la revisión y se reutilizan capas y caché cuando es posible. Los pesos y el escalador del checkout no se regeneran. Para actualizar también el **comando instalado**, revisa y ejecuta el `install.sh` de la copia administrada; actualizar la aplicación no sustituye automáticamente el lanzador.

## 11. Desinstalación

`predictor uninstall` detiene y elimina los contenedores del proyecto administrado y el comando instalado. Conserva el repositorio administrado, los artefactos del modelo, la imagen y el volumen de caché. `predictor uninstall --purge` solicita escribir `yes` y también elimina la copia administrada limpia y sus volúmenes; elimina la imagen propia solo si ningún otro contenedor la usa. La copia original de desarrollo no se elimina.

Si todavía no has iniciado la aplicación y no existe la copia administrada, ambos
comandos pueden retirar el lanzador aunque Docker esté detenido o no esté
instalado. `--purge` sigue solicitando `yes`. En este caso no se inspeccionan ni
eliminan recursos de Docker: si la copia se borró previamente por separado,
pueden quedar contenedores, imágenes o volúmenes que debes revisar por tu cuenta.

Por seguridad, el borrado completo rechaza carpetas con cambios, archivos no rastreados o ignorados, volúmenes usados por otro proyecto y carpetas sin la marca de propiedad del lanzador. Las copias administradas creadas por versiones antiguas sin esa marca no se eliminan automáticamente. Respalda tus datos y revisa esas carpetas manualmente. No ejecutes el comando desde dentro de la carpeta que deseas borrar. Si instalaste el comando en un directorio protegido, puede solicitar `sudo` para retirarlo.

## 12. Solución de problemas

| Problema | Acción segura |
|---|---|
| Docker no responde | Inicia Docker Desktop o el servicio y revisa `docker info` y tus permisos de usuario. |
| Git o Compose no disponible | Instala Git o el complemento oficial de Docker Compose y verifica sus versiones. |
| Puerto ocupado | Usa `PDP_PORT=8002 predictor`; no detengas el otro servicio. |
| `predictor: command not found` | Ejecuta `./install.sh`, revisa el directorio informado y `PATH`; usa la ruta completa si hace falta. |
| Permiso denegado | Elige un `PDP_BIN_DIR` escribible o permite `sudo` solo para el directorio protegido; verifica acceso al daemon Docker. |
| Actualización fallida o checkout sucio | Revisa `git status` en `PDP_REPO_DIR`, guarda tus archivos y resuelve el estado sin reset destructivo. Comprueba también conexión y credenciales Git. |
| Falta memoria o disco | Libera recursos disponibles o asigna más memoria a Docker; no elimines volúmenes ajenos. |
| Descarga Hugging Face fallida | Comprueba Internet y ejecuta `predictor logs`; vuelve a intentar. La primera descarga puede ser lenta. |
| Checkpoint ausente o 503 | Consulta `predictor logs`; comprueba que la copia y la imagen contienen `modelo.pt` y `scaler.joblib` compatibles. No sustituyas pesos sin validación. |
| Tiempo de espera de red neuronal | Consulta registros y recursos; prueba `PDP_READY_TIMEOUT=1800 predictor`. |
| Navegador no se abre | Abre manualmente la URL impresa; en Linux sin entorno gráfico esto es normal. |
| Resultado inesperado | Revisa el texto completo y las limitaciones; la red no garantiza exactitud ni mide éxito de Llama. |

## 13. Preguntas frecuentes

**¿Necesito Python, Ollama o GPU?** No en el anfitrión cuando usas Docker. **¿Funciona sin Internet?** El contenedor puede reutilizar un Jina ya descargado, pero el lanzador consulta Git en cada inicio y la primera construcción/descarga requiere conexión. **¿Por qué tarda al principio?** Construye la imagen y descarga el codificador. **¿Por qué salen Easy los textos cortos?** Se observó un cambio grande de distribución respecto de los enunciados de entrenamiento; no se ha demostrado que la longitud sea la única causa. **¿Qué significa confianza?** Es el softmax no calibrado descrito arriba. **¿Puedo cambiar la política?** Sí, mediante `PDP_DECISION_POLICY`; usa `argmax` para volver a la original. **¿Cómo elimino todo?** Consulta la sección 11 y usa `predictor uninstall --purge` con confirmación.

## 14. Limitaciones conocidas

Las particiones originales de entrenamiento y la revisión histórica exacta de Jina no están disponibles. La evaluación de umbrales no es independiente de forma verificable del entrenamiento original. Los prompts cortos presentan un desplazamiento de distribución; no hay un conjunto de prueba corto con etiquetas validadas suficiente. La mejora de macro-F1 con umbrales fue inconclusa y hubo pérdidas por clase. Estos resultados describen TACO, no una evaluación de capacidad de Llama. Consulta el [informe de umbrales](../../modeling/results/threshold_tuning/report.md) y el [diagnóstico](../../modeling/results/diagnostics/report.md).
