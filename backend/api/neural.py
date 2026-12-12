from functools import lru_cache
from pathlib import Path
from threading import Lock

from .schemas import PredictionDetails, PredictionResponse

MODEL_DIR = (
    Path(__file__).resolve().parents[2]
    / "modeling/neural_network/resultados_red/results/n6000"
)
_lock = Lock()


@lru_cache(maxsize=1)
def load_predictor():
    from modeling.neural_network.predecir import cargar_jina, cargar_modelo

    model, scaler = cargar_modelo(MODEL_DIR)
    return model, scaler, cargar_jina()


def predict_neural(prompt: str) -> PredictionResponse:
    from modeling.neural_network.predecir import CLASES, predecir

    with _lock:
        probabilities = predecir([prompt], *load_predictor())[0]
    index = int(probabilities.argmax())
    return PredictionResponse(
        predictor="neural",
        difficulty=CLASES[index],
        confidence=float(probabilities[index]),
        estimated_success_rate=None,
        model_target="TACO",
        details=PredictionDetails(
            description=(
                "La red estima la dificultad según las etiquetas de TACO. "
                "Cannot Solve corresponde a la categoría Very Hard de TACO. "
                "La confianza no mide la probabilidad de éxito de Llama."
            ),
            word_count=len(prompt.split()),
            line_count=len(prompt.splitlines()),
        ),
    )
