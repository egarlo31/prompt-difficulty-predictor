"""
Red para predecir la dificultad de un prompt (TACO).

Arquitectura (según el diagrama):
    Prompt -> Jina v2 Base Code (congelado) -> embedding (768)
    Prompt -> características numéricas -> MLP -> vector (64)
    Concatenación (768 + 64) -> Clasificador MLP -> Softmax -> 4 clases

Uso (desde la carpeta modeling/):
    # PASO 1: calcular y guardar los embeddings de Jina (una sola vez)
    python neural_network/network.py embeddings

    # PASOS 2-4: características, modelo, entrenamiento y evaluación
    python neural_network/network.py entrenar

Si tus columnas no se llaman "prompt" y "label":
    python neural_network/network.py entrenar --col-prompt enunciado --col-etiqueta clase
"""

import argparse
import json
import re
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset

CLASES = ["Easy", "Medium", "Hard", "Cannot Solve"]
CLASE_A_ID = {c.lower(): i for i, c in enumerate(CLASES)}
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

# Rutas por defecto (relativas a modeling/). Cámbialas si las tuyas son otras.
RUTA_DATOS = "data/processed/labeled_prompts.csv"
RUTA_EMB = "data/processed/emb_jina.npy"
RUTA_SALIDA = "results/neural_network"


# ---------------------------------------------------------------
# Datos
# ---------------------------------------------------------------
def cargar_datos(ruta, col_prompt="prompt", col_etiqueta="label"):
    """Lee CSV / JSONL / Parquet y devuelve el DataFrame limpio.
    La etiqueta puede venir como texto ("Easy") o como entero 0..3."""
    ruta = Path(ruta)
    if ruta.suffix == ".parquet":
        df = pd.read_parquet(ruta)
    elif ruta.suffix in (".jsonl", ".json"):
        df = pd.read_json(ruta, lines=ruta.suffix == ".jsonl")
    else:
        df = pd.read_csv(ruta)

    for col in (col_prompt, col_etiqueta):
        if col not in df.columns:
            raise KeyError(
                f"No existe la columna '{col}'. Columnas disponibles: {list(df.columns)}"
            )

    df = df.dropna(subset=[col_prompt, col_etiqueta]).copy()
    df[col_prompt] = df[col_prompt].astype(str)
    df = df[df[col_prompt].str.strip().str.len() > 0]

    if pd.api.types.is_numeric_dtype(df[col_etiqueta]):
        df["y"] = df[col_etiqueta]
    else:
        df["y"] = df[col_etiqueta].astype(str).str.strip().str.lower().map(CLASE_A_ID)
        if df["y"].isna().any():
            malas = df.loc[df["y"].isna(), col_etiqueta].unique()
            raise ValueError(f"Etiquetas no reconocidas: {malas}. Esperadas: {CLASES}")
    
    df["y"] = df["y"].astype(int)
    df = df.rename(columns={col_prompt: "prompt"})
    return df.reset_index(drop=True)

# ---------------------------------------------------------------
# PASO 1: Embeddings con Jina (congelado -> se calculan UNA vez)
# ---------------------------------------------------------------
def calcular_embeddings(textos, ruta_salida=RUTA_EMB):
    from transformers import AutoModel

    jina = AutoModel.from_pretrained(
        "jinaai/jina-embeddings-v2-base-code", trust_remote_code=True
    ).to(DEVICE)
    jina.eval()

    # encode() ya hace tokenización + mean pooling; devuelve vectores de 768
    emb = jina.encode(textos, batch_size=16, max_length=1024)
    emb = np.asarray(emb, dtype=np.float32)

    Path(ruta_salida).parent.mkdir(parents=True, exist_ok=True)
    np.save(ruta_salida, emb)
    print(f"Embeddings guardados en {ruta_salida} con forma {emb.shape}")
    return emb


# ---------------------------------------------------------------
# PASO 2: Características numéricas (calculadas del propio texto)
# ---------------------------------------------------------------
NOMBRES_CARACTERISTICAS = [
    "log_caracteres",
    "log_palabras",
    "log_lineas",
    "n_ejemplos",
    "n_restricciones",
    "log_cantidad_numeros",
    "log10_numero_maximo",
    "proporcion_simbolos",
    "menciona_modulo",
    "menciona_consultas",
]


def extraer_caracteristicas(textos):
    filas = []
    for t in textos:
        palabras = t.split()
        numeros = [int(x) for x in re.findall(r"\d+", t) if len(x) <= 18]
        max_num = max(numeros) if numeros else 0
        simbolos = sum(1 for c in t if c in "+-*/%^<>=[]{}()|&")
        filas.append([
            np.log1p(len(t)),
            np.log1p(len(palabras)),
            np.log1p(t.count("\n") + 1),
            len(re.findall(r"\bexamples?\b|\bsample\b", t, flags=re.I)),
            len(re.findall(r"\bconstraints?\b", t, flags=re.I)),
            np.log1p(len(numeros)),
            np.log10(max_num + 1),
            simbolos / max(len(t), 1),
            int(bool(re.search(r"modulo|10\^9\s*\+\s*7|1000000007|998244353", t, re.I))),
            int(bool(re.search(r"\bquer(y|ies)\b", t, re.I))),
        ])
    return np.asarray(filas, dtype=np.float32)


# ---------------------------------------------------------------
# PASO 3: Modelo
# ---------------------------------------------------------------
class RedDificultad(nn.Module):
    def __init__(self, dim_emb=768, dim_num=10, dim_rama_num=64,
                 oculta=256, n_clases=4, dropout=0.3):
        super().__init__()
        # Normaliza el embedding de Jina (su escala puede variar)
        self.norm_emb = nn.LayerNorm(dim_emb)
        # Rama de características numéricas (MLP de la imagen)
        self.rama_num = nn.Sequential(
            nn.Linear(dim_num, 64), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(64, dim_rama_num), nn.ReLU(),
        )
        # Clasificador final (capa densa + softmax)
        self.clasificador = nn.Sequential(
            nn.Linear(dim_emb + dim_rama_num, oculta), nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(oculta, n_clases),  # el softmax lo aplica la pérdida
        )

    def forward(self, emb, num):
        h_emb = self.norm_emb(emb)
        h_num = self.rama_num(num)
        x = torch.cat([h_emb, h_num], dim=1)  # concatenación
        return self.clasificador(x)           # logits


# ---------------------------------------------------------------
# PASO 4: Entrenamiento y evaluación
# ---------------------------------------------------------------
def fijar_semilla(s):
    np.random.seed(s)
    torch.manual_seed(s)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(s)


@torch.no_grad()
def predecir(modelo, dl):
    modelo.eval()
    preds, reales = [], []
    for e, n, t in dl:
        p = modelo(e.to(DEVICE), n.to(DEVICE)).argmax(1).cpu()
        preds += p.tolist()
        reales += t.tolist()
    return np.array(reales), np.array(preds)


def entrenar(emb, num, y, epocas=60, lr=1e-3, batch=64, paciencia=8,
             salida=RUTA_SALIDA, semilla=42):
    fijar_semilla(semilla)

    # 70% entrenamiento / 15% validación / 15% prueba (estratificado)
    idx = np.arange(len(y))
    idx_tr, idx_tmp = train_test_split(
        idx, test_size=0.30, stratify=y, random_state=semilla)
    idx_va, idx_te = train_test_split(
        idx_tmp, test_size=0.50, stratify=y[idx_tmp], random_state=semilla)

    # El escalador se ajusta SOLO con entrenamiento (evita fuga de datos)
    scaler = StandardScaler().fit(num[idx_tr])
    num_esc = scaler.transform(num).astype(np.float32)

    def loader(ids, shuffle):
        ds = TensorDataset(
            torch.tensor(emb[ids]), torch.tensor(num_esc[ids]),
            torch.tensor(y[ids], dtype=torch.long),
        )
        return DataLoader(ds, batch_size=batch, shuffle=shuffle)

    dl_tr, dl_va, dl_te = loader(idx_tr, True), loader(idx_va, False), loader(idx_te, False)

    config = dict(dim_emb=int(emb.shape[1]), dim_num=int(num.shape[1]))
    modelo = RedDificultad(**config).to(DEVICE)

    # Pesos por clase: hay muchos más Easy que Hard
    conteo = np.bincount(y[idx_tr], minlength=len(CLASES))
    pesos = torch.tensor(len(idx_tr) / (len(CLASES) * np.maximum(conteo, 1)),
                         dtype=torch.float32).to(DEVICE)
    perdida = nn.CrossEntropyLoss(weight=pesos)
    opt = torch.optim.AdamW(modelo.parameters(), lr=lr, weight_decay=1e-4)

    mejor_f1, mejor_estado, sin_mejora = -1.0, None, 0
    historial = []

    for ep in range(epocas):
        modelo.train()
        total = 0.0
        for e, n, t in dl_tr:
            e, n, t = e.to(DEVICE), n.to(DEVICE), t.to(DEVICE)
            opt.zero_grad()
            loss = perdida(modelo(e, n), t)
            loss.backward()
            opt.step()
            total += loss.item() * len(t)

        reales, preds = predecir(modelo, dl_va)
        f1_va = f1_score(reales, preds, average="macro", zero_division=0)
        historial.append(dict(epoca=ep + 1, perdida_train=total / len(idx_tr),
                              f1_macro_val=f1_va))
        print(f"Época {ep+1:02d} | pérdida: {total/len(idx_tr):.4f} | F1 macro val: {f1_va:.4f}")

        # Nos quedamos con el mejor modelo según validación
        if f1_va > mejor_f1:
            mejor_f1, sin_mejora = f1_va, 0
            mejor_estado = {k: v.detach().cpu().clone() for k, v in modelo.state_dict().items()}
        else:
            sin_mejora += 1
            if sin_mejora >= paciencia:
                print(f"Parada temprana en la época {ep+1}")
                break

    modelo.load_state_dict(mejor_estado)

    # Evaluación final en el conjunto de prueba (se usa una sola vez)
    reales, preds = predecir(modelo, dl_te)
    print("\n=== Resultados en prueba ===")
    print(classification_report(reales, preds, labels=range(len(CLASES)),
                                target_names=CLASES, zero_division=0))
    print("Matriz de confusión (filas = real, columnas = predicho):")
    print(confusion_matrix(reales, preds, labels=range(len(CLASES))))

    # Guardado para usarlo luego en inference/backend
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": modelo.state_dict(), "config": config, "clases": CLASES},
               salida / "modelo.pt")
    joblib.dump(scaler, salida / "scaler.joblib")
    (salida / "caracteristicas.json").write_text(
        json.dumps(NOMBRES_CARACTERISTICAS, indent=2), encoding="utf-8")
    pd.DataFrame(historial).to_csv(salida / "historial.csv", index=False)
    print(f"\nModelo, escalador e historial guardados en {salida}/")
    return modelo, scaler


# ---------------------------------------------------------------
# Línea de comandos
# ---------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(description="Red predictora de dificultad de prompts")
    sub = p.add_subparsers(dest="cmd", required=True)

    for nombre in ("embeddings", "entrenar"):
        s = sub.add_parser(nombre)
        s.add_argument("--datos", default=RUTA_DATOS)
        s.add_argument("--col-prompt", default="prompt")
        s.add_argument("--col-etiqueta", default="label")
        s.add_argument("--emb", default=RUTA_EMB)
        if nombre == "entrenar":
            s.add_argument("--epocas", type=int, default=60)
            s.add_argument("--lr", type=float, default=1e-3)
            s.add_argument("--batch", type=int, default=64)
            s.add_argument("--salida", default=RUTA_SALIDA)

    a = p.parse_args()
    df = cargar_datos(a.datos, a.col_prompt, a.col_etiqueta)
    print(f"{len(df)} prompts cargados. Distribución:")
    print(df["y"].map(lambda i: CLASES[i]).value_counts())

    if a.cmd == "embeddings":
        calcular_embeddings(df["prompt"].tolist(), a.emb)
    else:
        emb = np.load(a.emb)
        if len(emb) != len(df):
            raise ValueError(
                f"Los embeddings ({len(emb)}) no coinciden con los datos ({len(df)}). "
                "Vuelve a correr el comando 'embeddings'.")
        num = extraer_caracteristicas(df["prompt"].tolist())
        entrenar(emb, num, df["y"].to_numpy(), epocas=a.epocas, lr=a.lr,
                 batch=a.batch, salida=a.salida)


if __name__ == "__main__":
    main()