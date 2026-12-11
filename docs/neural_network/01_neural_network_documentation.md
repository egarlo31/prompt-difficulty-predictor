# Documentación de la red neuronal: predictor de dificultad de prompts

Proyecto de Redes Neuronales y Aprendizaje Profundo · ESCOM, IPN · Avance al corte de diciembre de 2026

## 1. Objetivo

La red predice qué tan difícil es un problema de programación (los prompts del conjunto de datos TACO) para un modelo de lenguaje. Recibe el enunciado del problema y responde con una de cuatro clases:

- **Easy**: el modelo lo resuelve sin problema.
- **Medium**: el modelo lo resuelve con dificultad intermedia.
- **Hard**: el modelo lo resuelve con mucha dificultad.
- **Cannot Solve**: el modelo no logra resolverlo.

La idea del proyecto es que las etiquetas salgan de un sandbox del equipo: Llama 3.1 8B responde cada problema, se ejecuta su código contra las pruebas de TACO y, según el resultado, se asigna la clase.

**Etiquetas usadas hasta ahora (provisionales):** la red se entrenó con la dificultad que ya trae TACO en cada problema: EASY → Easy, MEDIUM → Medium, MEDIUM_HARD y HARD → Hard, VERY_HARD → Cannot Solve. Esto mide qué tan difícil es el problema según TACO, no si Llama logró resolverlo. Por eso "Cannot Solve" significa aquí "VERY_HARD de TACO". El código no cambia cuando se usen las etiquetas del sandbox: solo se reemplaza el archivo de datos y se vuelve a entrenar.

## 2. Estado actual

- **Hecho:** la red completa está programada y funciona de principio a fin: carga de datos, cálculo de embeddings con Jina, características numéricas, entrenamiento, evaluación y guardado del modelo. También hay un script (`predecir.py`) que recibe un prompt nuevo y devuelve su dificultad.
- **Entrenada con datos reales de TACO:** 6000 problemas, con etiquetas provisionales basadas en la dificultad de TACO. Resultado en prueba: exactitud de 0.51 y F1 macro de 0.46 (ver la sección 8).
- **Pendiente:** reentrenar con las etiquetas reales del sandbox (si se usan) y conectar el modelo con las carpetas `inference` y `backend`.

## 3. Cómo funciona la red, en palabras simples

La red lee el mismo prompt por dos caminos y junta lo que aprende de cada uno.

1. **Camino del texto.** Un modelo ya entrenado llamado Jina v2 Base Code lee el enunciado y lo convierte en un *embedding*: una lista de 768 números que resume de qué trata el texto. Jina se usa "congelado", es decir, no se modifica ni se reentrena. Por eso sus embeddings se calculan una sola vez y se guardan en un archivo.
2. **Camino de los datos numéricos.** Del enunciado se calculan 10 medidas simples (largo, cantidad de ejemplos, tamaño de los números, etc.). Un pequeño MLP (red de capas densas) las transforma en un vector de 64 números.
3. **Concatenación.** Los 768 números del texto y los 64 del camino numérico se pegan en un solo vector de 832 números.
4. **Clasificador.** Otro MLP recibe ese vector y produce una puntuación para cada una de las 4 clases. Con la función softmax esas puntuaciones se convierten en probabilidades, y la clase con mayor probabilidad es la predicción.

| Parte | Entrada | Salida |
|---|---|---|
| Jina v2 Base Code (congelado) | Texto del prompt | Embedding de 768 números |
| MLP de características numéricas | 10 medidas del texto | Vector de 64 números |
| Concatenación | 768 + 64 | Vector de 832 números |
| Clasificador (MLP + softmax) | Vector de 832 | Probabilidad de cada una de las 4 clases |

## 4. Las cuatro partes del código

Todo el código está en un solo archivo, `network.py`, organizado en cuatro pasos.

### Paso 1: embeddings con Jina

Se usa el modelo `jinaai/jina-embeddings-v2-base-code`. Cada prompt se convierte en un vector de 768 números (con un máximo de 1024 tokens de texto). El resultado se guarda en un archivo `.npy` para no repetir este cálculo, que es el más lento.

### Paso 2: características numéricas

Se calculan directamente del texto del prompt. Las medidas de tamaño usan logaritmo para que los textos muy largos no dominen.

| Característica | Qué mide |
|---|---|
| log_caracteres | Largo del texto en caracteres |
| log_palabras | Cantidad de palabras |
| log_lineas | Cantidad de líneas |
| n_ejemplos | Cuántas veces aparecen las palabras example o sample |
| n_restricciones | Cuántas veces aparece la palabra constraints |
| log_cantidad_numeros | Cantidad de números en el texto |
| log10_numero_maximo | Tamaño del número más grande (por ejemplo, 10^9) |
| proporcion_simbolos | Proporción de símbolos matemáticos y de código |
| menciona_modulo | Si pide el resultado módulo un número grande (por ejemplo, 1000000007) |
| menciona_consultas | Si habla de consultas (queries) |

Estas 10 son un punto de partida y se pueden agregar o quitar según los resultados con los datos reales.

### Paso 3: el modelo

- **Normalización del embedding:** una capa que ajusta la escala del vector de Jina para que el entrenamiento sea más estable.
- **Camino numérico:** 10 → 64 → 64 neuronas, con activación ReLU y dropout de 0.3.
- **Clasificador:** 832 → 256 → 4 neuronas, con ReLU y dropout de 0.3. El softmax lo aplica la función de pérdida.

El dropout apaga neuronas al azar durante el entrenamiento para evitar que la red memorice los ejemplos.

### Paso 4: entrenamiento y evaluación

- **División de los datos:** 70% entrenamiento, 15% validación y 15% prueba, manteniendo la misma proporción de clases en cada parte.
- **Escalado:** las características numéricas se estandarizan usando solo los datos de entrenamiento, para que la prueba no influya en el entrenamiento.
- **Pesos por clase:** las clases con pocos ejemplos (como Hard) pesan más en la pérdida, porque hay muchos más Easy.
- **Optimización:** AdamW con tasa de aprendizaje de 0.001, hasta 60 épocas.
- **Parada temprana:** después de cada época se mide el F1 macro en validación (el promedio del F1 de las 4 clases). Si no mejora durante 8 épocas seguidas, el entrenamiento se detiene y se conserva el mejor modelo.
- **Evaluación final:** el conjunto de prueba se usa una sola vez al final. Se imprime el reporte por clase y la matriz de confusión.
- **Guardado:** se guardan el modelo, el escalador, la lista de características y el historial de entrenamiento.

Se eligió el F1 macro y no la exactitud porque las clases están desbalanceadas: una red que siempre respondiera Easy tendría buena exactitud pero sería inútil.

## 5. Archivos del proyecto

| Archivo | Ubicación | Para qué sirve |
|---|---|---|
| `network.py` | `modeling/neural_network/` | La red completa y la línea de comandos |
| `crear_datos_pruebas.py` | `modeling/neural_network/` | Genera datos sintéticos para probar el código |
| `preparar_datos_taco.py` | `modeling/neural_network/` | Arma el archivo de datos a partir de TACO (etiquetas provisionales) |
| `predecir.py` | `modeling/neural_network/` | Predice la dificultad de un prompt nuevo con el modelo entrenado |
| `labeled_prompts.csv` | `modeling/data/processed/` | Datos con etiquetas (prompt, label, dificultad_taco) |
| `emb_jina.npy` | `modeling/data/processed/` | Embeddings guardados |
| `modelo.pt`, `scaler.joblib`, `caracteristicas.json`, `historial.csv` | `modeling/results/` (una carpeta por corrida) | Resultados del entrenamiento |

## 6. Entorno de trabajo

- Python 3.12 en un entorno virtual (`.venv`).
- Librerías: numpy, pandas, scikit-learn, joblib, pyarrow, torch (versión para procesador), einops y **transformers 4.46.3**.
- El entrenamiento final se hizo en Google Colab (con GPU), porque el Control inteligente de aplicaciones de Windows bloqueaba librerías de Python en el equipo local.
- Importante: con transformers 5.x el modelo Jina no carga (ver la sección de problemas). Conviene fijar esa versión en el archivo de requisitos del proyecto.

## 7. Cómo ejecutarlo

Todos los comandos se corren desde la carpeta `modeling`.

Con los datos reales:

```
python neural_network\network.py embeddings
python neural_network\network.py entrenar
```

Con TACO como fuente de datos (etiquetas provisionales):

```
python neural_network\preparar_datos_taco.py --descargar --max-ejemplos 6000
python neural_network\network.py embeddings
python neural_network\network.py entrenar
```

Para predecir la dificultad de un prompt nuevo con el modelo entrenado:

```
python neural_network\predecir.py --modelo results/n6000 --texto "Given an array of n integers, ..."
```

Con datos de prueba:

```
python neural_network\crear_datos_pruebas.py --n 200 --salida data/processed/prueba_jina
python neural_network\network.py embeddings --datos data/processed/prueba_jina/labeled_prompts.csv --emb data/processed/prueba_jina/emb_jina.npy
python neural_network\network.py entrenar --datos data/processed/prueba_jina/labeled_prompts.csv --emb data/processed/prueba_jina/emb_jina.npy --salida results/prueba_jina
```

Si las columnas del archivo real no se llaman `prompt` y `label`, se indican con `--col-prompt` y `--col-etiqueta`.

## 8. Pruebas realizadas

| Prueba | Datos | Embeddings | Resultado en prueba |
|---|---|---|---|
| 1 | 2000 prompts sintéticos | Falsos (aleatorios) | Exactitud de 0.99; parada temprana en la época 9 |
| 2 | 200 prompts sintéticos | Reales de Jina | Exactitud de 0.97 con 30 ejemplos de prueba; parada temprana en la época 18 |
| 3 | 997 problemas de TACO | Reales de Jina | Exactitud de 0.38 y F1 macro de 0.36 con 150 ejemplos de prueba |
| 4 | 6000 problemas de TACO | Reales de Jina | Exactitud de 0.51 y F1 macro de 0.46 con 900 ejemplos de prueba |

Las pruebas 1 y 2 sirven solo para comprobar que el código funciona: los datos son sintéticos y fáciles de separar, y sus cifras altas no significan nada sobre la calidad de la red.

### Resultado principal (prueba 4)

Datos: 6000 problemas de TACO tomados al azar (2605 Easy, 1709 Hard, 965 Medium y 721 Cannot Solve), divididos en 70% entrenamiento, 15% validación y 15% prueba. El entrenamiento se detuvo en la época 10.

| Clase | Precisión | Cobertura (recall) | F1 | Ejemplos |
|---|---|---|---|---|
| Easy | 0.73 | 0.62 | 0.67 | 391 |
| Medium | 0.29 | 0.28 | 0.29 | 145 |
| Hard | 0.42 | 0.47 | 0.44 | 256 |
| Cannot Solve | 0.40 | 0.51 | 0.45 | 108 |
| Total | | | Exactitud 0.51, F1 macro 0.46 | 900 |

Matriz de confusión (filas = clase real, columnas = clase predicha):

| Real \ Predicho | Easy | Medium | Hard | Cannot Solve |
|---|---|---|---|---|
| Easy | 244 | 67 | 69 | 11 |
| Medium | 45 | 41 | 50 | 9 |
| Hard | 43 | 32 | 120 | 61 |
| Cannot Solve | 4 | 2 | 47 | 55 |

### Cómo interpretar los resultados

- **Mejor que el azar.** Con 4 clases, adivinar daría un F1 macro cercano a 0.25 y una red que siempre respondiera Easy acertaría el 43% de la prueba. La red llega a 51% de exactitud y a 0.46 de F1 macro, así que sí capta una señal, aunque no es una red precisa.
- **Más datos ayudaron.** Con 997 problemas la exactitud fue de 0.38. Con 6000 subió a 0.51.
- **Los errores son sobre todo entre clases vecinas.** Solo 11 de 391 problemas Easy se predijeron como Cannot Solve, y solo 6 de 108 Cannot Solve se predijeron como Easy o Medium. La red capta el orden de la dificultad, aunque no siempre acierta el escalón exacto.
- **Medium es la clase más débil** (F1 de 0.29): al ser la intermedia, se confunde con las demás.
- **Hay algo de sobreajuste.** La pérdida de entrenamiento siguió bajando mientras el F1 en validación dejó de mejorar después de la época 2. Por eso el programa conserva el mejor modelo según validación.

### Limitaciones

- Las etiquetas son la dificultad según TACO, no si Llama 3.1 8B resolvió el problema, y esa dificultad viene de escalas distintas de cada plataforma, así que es ruidosa.
- Jina se usa congelado y solo se entrena el clasificador, lo que limita lo que la red puede aprender.
- Con otra división aleatoria de los datos, las cifras podrían moverse unos puntos.


