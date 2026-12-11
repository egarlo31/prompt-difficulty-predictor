"""
Arma data/processed/labeled_prompts.csv usando la dificultad que ya trae TACO
(columna "difficulty") como etiqueta PROVISIONAL.

IMPORTANTE: esta etiqueta dice qué tan difícil es el problema según TACO, no si
Llama 3.1 8B logró resolverlo. Sirve para tener una red entrenada y funcionando
mientras llegan las etiquetas reales del sandbox. Hay que decirlo en el reporte.

Correspondencia de clases:
    EASY                    -> Easy
    MEDIUM                  -> Medium
    MEDIUM_HARD, HARD       -> Hard
    VERY_HARD               -> Cannot Solve
    (otras / desconocidas)  -> se descartan

Uso (desde la carpeta modeling/):
    python neural_network/preparar_datos_taco.py
    python neural_network/preparar_datos_taco.py --max-ejemplos 3000
    python neural_network/preparar_datos_taco.py --descargar     # baja el split de prueba de TACO (1000 problemas)

Primero busca archivos de TACO dentro de data/raw (parquet, arrow, jsonl, json, csv).
"""

import argparse
from pathlib import Path

import pandas as pd

MAPA = {
    "EASY": "Easy",
    "MEDIUM": "Medium",
    "MEDIUM_HARD": "Hard",
    "HARD": "Hard",
    "VERY_HARD": "Cannot Solve",
}
COLS_PROMPT = ("question", "prompt")
COL_DIF = "difficulty"


def _elegir_columnas(nombres):
    col_p = next((c for c in COLS_PROMPT if c in nombres), None)
    if col_p is None or COL_DIF not in nombres:
        return None
    return col_p


def leer_archivo(ruta):
    """Devuelve un DataFrame con columnas [prompt, dificultad_taco] o None."""
    try:
        sufijo = ruta.suffix.lower()
        if sufijo == ".parquet":
            import pyarrow.parquet as pq
            col_p = _elegir_columnas(pq.ParquetFile(ruta).schema.names)
            if col_p is None:
                return None
            df = pd.read_parquet(ruta, columns=[col_p, COL_DIF])
        elif sufijo == ".arrow":
            import pyarrow as pa
            with pa.memory_map(str(ruta)) as f:
                try:
                    tabla = pa.ipc.open_stream(f).read_all()
                except pa.ArrowInvalid:
                    tabla = pa.ipc.open_file(f).read_all()
            col_p = _elegir_columnas(tabla.schema.names)
            if col_p is None:
                return None
            df = tabla.select([col_p, COL_DIF]).to_pandas()
        elif sufijo in (".jsonl", ".json"):
            df = pd.read_json(ruta, lines=sufijo == ".jsonl")
            col_p = _elegir_columnas(list(df.columns))
            if col_p is None:
                return None
            df = df[[col_p, COL_DIF]]
        elif sufijo == ".csv":
            df = pd.read_csv(ruta)
            col_p = _elegir_columnas(list(df.columns))
            if col_p is None:
                return None
            df = df[[col_p, COL_DIF]]
        else:
            return None
    except Exception as e:  # archivo ilegible o con otro formato: se ignora
        print(f"  (se omite {ruta.name}: {type(e).__name__})")
        return None
    return df.rename(columns={col_p: "prompt", COL_DIF: "dificultad_taco"})


def buscar_en(carpeta):
    partes = []
    for ruta in sorted(Path(carpeta).rglob("*")):
        if ruta.is_file() and ruta.suffix.lower() in (".parquet", ".arrow", ".jsonl", ".json", ".csv"):
            df = leer_archivo(ruta)
            if df is not None and len(df):
                print(f"  usando {ruta} ({len(df)} filas)")
                partes.append(df)
    return pd.concat(partes, ignore_index=True) if partes else None


def descargar_test(destino):
    from huggingface_hub import snapshot_download
    print("Descargando el split de prueba de BAAI/TACO (puede pedir sesión de Hugging Face)...")
    snapshot_download(
        repo_id="BAAI/TACO", repo_type="dataset",
        allow_patterns=["ALL/test-*", "test/*"], local_dir=str(destino),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--raw", default="data/raw")
    p.add_argument("--salida", default="data/processed/labeled_prompts.csv")
    p.add_argument("--max-ejemplos", type=int, default=None,
                   help="usar solo una muestra aleatoria (más rápido)")
    p.add_argument("--descargar", action="store_true")
    p.add_argument("--semilla", type=int, default=42)
    a = p.parse_args()

    raw = Path(a.raw)
    raw.mkdir(parents=True, exist_ok=True)

    if a.descargar:
        descargar_test(raw / "taco_hf")

    print(f"Buscando datos de TACO en {raw}/ ...")
    df = buscar_en(raw)
    if df is None:
        print("\nNo encontré archivos de TACO con las columnas 'question' y 'difficulty'.")
        print("Corre de nuevo con --descargar, o indica otra carpeta con --raw.")
        raise SystemExit(1)

    df["prompt"] = df["prompt"].astype(str)
    df["dificultad_taco"] = df["dificultad_taco"].astype(str).str.strip().str.upper()
    df = df[df["prompt"].str.strip().str.len() > 0]
    df = df.drop_duplicates(subset="prompt")
    df["label"] = df["dificultad_taco"].map(MAPA)
    descartados = int(df["label"].isna().sum())
    df = df.dropna(subset=["label"])
    if descartados:
        print(f"Se descartaron {descartados} problemas sin dificultad conocida.")

    if a.max_ejemplos and len(df) > a.max_ejemplos:
        df = df.sample(n=a.max_ejemplos, random_state=a.semilla)

    df = df.reset_index(drop=True)
    salida = Path(a.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    df[["prompt", "label", "dificultad_taco"]].to_csv(salida, index=False)

    print(f"\nListo: {len(df)} prompts guardados en {salida}")
    print(df["label"].value_counts())


if __name__ == "__main__":
    main()