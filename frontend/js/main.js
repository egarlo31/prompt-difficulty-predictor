const examplePrompts = [
  {
    prompt:
      "Escribe una función en Python llamada `is_palindrome(s)` que reciba una cadena de texto y determine si es un palíndromo (se lee igual al derecho y al revés), ignorando mayúsculas y espacios.",
  },
  {
    prompt:
      "Dado un arreglo de números enteros `nums` y un entero `target`, retorna los índices de los dos números que sumen `target`.\nPuedes asumir que cada entrada tendrá exactamente una solución y no puedes usar el mismo elemento dos veces. Complejidad esperada: O(n).",
  },
  {
    prompt:
      "Implementa una estructura de datos de Segment Tree con Lazy Propagation en C++ que soporte dos operaciones en un arreglo de tamaño N:\n1. Actualización de rango: sumar un valor val a todos los elementos en [L, R].\n2. Consulta de rango: calcular el máximo común divisor (MCD) de todos los elementos en [L, R]. Ambas operaciones deben ejecutarse en O(log N).",
  },
  {
    prompt:
      "Diseña y prueba formalmente un algoritmo distribuido bizantino tolerante a fallos asíncrono óptimo bajo particiones de red severas que resuelva consenso estricto en menos de 2 rondas sin supuestos de sincronía parcial, e incluye la prueba de corrección en Coq con extracción de código verificable.",
  },
];

let exampleIndex = 0;

function loadExamplePrompt() {
  resetOutput();
  const input = document.getElementById("inputText");
  const example = examplePrompts[exampleIndex];
  input.value = example.prompt;
  exampleIndex = (exampleIndex + 1) % examplePrompts.length;
  input.focus();
}

function clearAll() {
  const input = document.getElementById("inputText");
  input.value = "";
  input.focus();
  resetOutput();
}

function resetOutput() {
  const outputContainer = document.getElementById("output");
  const noneInfo = document.getElementById("noneinfo");
  const result = document.getElementById("result");
  const resultText = document.getElementById("resultText");

  resultText.replaceChildren();
  result.style.display = "none";
  noneInfo.style.display = "flex";
  outputContainer.classList.add("none");
}

async function copyToClipboard() {
  const resultText = document.getElementById("resultText");
  const copyBtn = document.getElementById("copyButton");

  if (!resultText.innerText.trim()) return;

  try {
    await navigator.clipboard.writeText(resultText.innerText);
    const originalText = copyBtn.innerText;
    copyBtn.innerText = "¡Copiado!";
    copyBtn.style.borderColor = "var(--status-easy)";
    copyBtn.style.color = "var(--status-easy)";

    setTimeout(() => {
      copyBtn.innerText = originalText;
      copyBtn.style.borderColor = "";
      copyBtn.style.color = "";
    }, 2000);
  } catch (err) {
    console.error("Error al copiar al portapapeles:", err);
  }
}

const inputText = document.getElementById("inputText");
inputText.addEventListener("input", resetOutput);

function element(className, text = "") {
  const node = document.createElement("div");
  node.className = className;
  node.textContent = text;
  return node;
}

function showOutput(content, isError = false) {
  document.getElementById("resultText").replaceChildren(content);
  document.getElementById("copyButton").disabled = isError;
  document.getElementById("noneinfo").style.display = "none";
  document.getElementById("result").style.display = "flex";
  document.getElementById("output").classList.remove("none");
}

function renderResult(data) {
  const badge = {
    Easy: "easy",
    Medium: "medium",
    Hard: "hard",
    "Cannot Solve": "cannot-solve",
  }[data.difficulty];
  if (!badge || !Number.isFinite(data.confidence) || !data.details) {
    throw new Error("La API devolvió una predicción incompleta.");
  }

  const header = element("result-header");
  header.append(
    element("result-label", "Dificultad estimada"),
    element("difficulty-badge " + badge, data.difficulty),
  );

  const metrics = element("result-metrics");
  function addMetric(label, value) {
    const row = element("metric-row");
    row.append(element("metric-name", label), element("metric-val", value));
    metrics.append(row);
  }

  addMetric("Predictor", data.predictor === "neural" ? "Red neuronal TACO" : "Reglas provisionales");
  addMetric("Confianza", (data.confidence * 100).toFixed(1) + "%");
  if (data.estimated_success_rate != null) {
    addMetric("Modelo objetivo", data.model_target);
    addMetric("Éxito estimado", data.estimated_success_rate.toFixed(1) + "%");
  }
  addMetric("Palabras", data.details.word_count);
  addMetric("Líneas", data.details.line_count);

  const content = document.createDocumentFragment();
  content.append(header, metrics, element("result-description", data.details.description));
  showOutput(content);
}

async function predictDifficulty() {
  const prompt = inputText.value.trim();
  if (!prompt) {
    inputText.focus();
    showOutput(element("result-description", "Ingresa un prompt para evaluar."), true);
    return;
  }

  const button = document.getElementById("predictBtn");
  const example = document.getElementById("exampleBtn");
  resetOutput();
  button.disabled = example.disabled = inputText.readOnly = true;
  button.textContent = "Analizando...";

  try {
    const response = await fetch("/api/v1/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt }),
      signal: AbortSignal.timeout(120000),
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(typeof data?.detail === "string" ? data.detail : "Error de la API (" + response.status + ").");
    }
    renderResult(data);
  } catch (error) {
    let message = "No se pudo consultar la API. Abre la interfaz desde FastAPI.";
    if (error.name === "TimeoutError") message = "La predicción tardó demasiado. Inténtalo de nuevo.";
    if (error.name === "Error") message = error.message;
    showOutput(element("result-description", message), true);
  } finally {
    button.disabled = example.disabled = inputText.readOnly = false;
    button.textContent = "Predecir Dificultad";
  }
}
