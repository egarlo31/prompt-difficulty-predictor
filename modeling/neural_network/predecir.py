"""
Predice la dificultad de uno o varios prompts con el modelo ya entrenado.

Uso (desde la carpeta modeling/, con predecir.py junto a network.py):
    python neural_network/predecir.py --modelo results/n6000 --texto "Given an array of n integers..."
    python neural_network/predecir.py --modelo results/n6000 --archivo prompt.txt

La carpeta del modelo debe tener modelo.pt y scaler.joblib (los genera 'entrenar').
"""

import argparse
from pathlib import Path

import joblib
import numpy as np
import torch

if __package__:
    from .network import CLASES, DEVICE, RedDificultad, extraer_caracteristicas
else:
    from network import CLASES, DEVICE, RedDificultad, extraer_caracteristicas


def cargar_modelo(carpeta):
    carpeta = Path(carpeta)
    ckpt = torch.load(carpeta / "modelo.pt", map_location=DEVICE)
    modelo = RedDificultad(**ckpt["config"]).to(DEVICE)
    modelo.load_state_dict(ckpt["state_dict"])
    modelo.eval()
    scaler = joblib.load(carpeta / "scaler.joblib")
    return modelo, scaler


def cargar_jina():
    from transformers import AutoModel

    jina = AutoModel.from_pretrained(
        "jinaai/jina-embeddings-v2-base-code", trust_remote_code=True,
        revision="516f4baf13dec4ddddda8631e019b5737c8bc250",
        code_revision="3baf9e3ac750e76e8edd3019170176884695fb94",
    ).to(DEVICE)
    jina.eval()
    return jina


@torch.no_grad()
def predecir(textos, modelo, scaler, jina):
    """Devuelve una matriz (n_textos, 4) con la probabilidad de cada clase."""
    emb = np.asarray(jina.encode(textos, batch_size=16, max_length=1024), dtype=np.float32)
    num = scaler.transform(extraer_caracteristicas(textos)).astype(np.float32)
    logits = modelo(torch.tensor(emb).to(DEVICE), torch.tensor(num).to(DEVICE))
    return torch.softmax(logits, dim=1).cpu().numpy()


def main():
    p = argparse.ArgumentParser(description="Predice la dificultad de un prompt")
    p.add_argument("--modelo", default="results/neural_network",
                   help="carpeta con modelo.pt y scaler.joblib")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--texto", help="el enunciado del problema, entre comillas")
    g.add_argument("--archivo", help="archivo de texto con el enunciado")
    a = p.parse_args()

    texto = a.texto if a.texto else Path(a.archivo).read_text(encoding="utf-8")
    modelo, scaler = cargar_modelo(a.modelo)
    jina = cargar_jina()
    probs = predecir([texto], modelo, scaler, jina)[0]

    print(f"\nDificultad predicha: {CLASES[int(probs.argmax())]}\n")
    for clase, pr in sorted(zip(CLASES, probs), key=lambda x: -x[1]):
        print(f"  {clase:<13} {pr:6.1%}")


if __name__ == "__main__":
    main()
