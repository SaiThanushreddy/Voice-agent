import os
import sys
import sqlite3
import subprocess
import zipfile
import pandas as pd
from pathlib import Path
HOME = Path.home()
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STRUCTURED_DIR = DATA_DIR / "structured"
UNSTRUCTURED_DIR = DATA_DIR / "unstructured"
CSV_PATH = BASE_DIR / "archive" / "salesdaily.csv"
KAGGLE_DATASET = "singhnavjot2062001/11000-medicine-details"
def create_dirs():
    print("[2/5] Loading structured dataset (salesdaily.csv)...")
    if not CSV_PATH.exists():
        print(f"  ERROR: {CSV_PATH} not found!")
        sys.exit(1)
    df = pd.read_csv(CSV_PATH)
    print(f"  Loaded {len(df)} rows, {len(df.columns)} columns")
    col_map = {
        "datum": "date",
        "M01AB": "diclofenac_sales",
        "M01AE": "ibuprofen_sales",
        "N02BA": "aspirin_sales",
        "N02BE": "paracetamol_sales",
        "N05B": "diazepam_sales",
        "N05C": "sleeping_pills_sales",
        "R03": "salbutamol_sales",
        "R06": "cetirizine_sales",
    }
    df.rename(columns=col_map, inplace=True)
    drug_cols = [
        "diclofenac_sales", "ibuprofen_sales", "aspirin_sales",
        "paracetamol_sales", "diazepam_sales", "sleeping_pills_sales",
        "salbutamol_sales", "cetirizine_sales",
    ]
    df["total_sales"] = df[drug_cols].sum(axis=1)
    print(f"  Columns: {list(df.columns)}")
    print("[3/5] Writing SQLite database...")
    db_path = STRUCTURED_DIR / "sales.db"
    conn = sqlite3.connect(str(db_path))
    df.to_sql("daily_sales", conn, if_exists="replace", index=False)
    conn.close()
    row_count = len(df)
    print(f"  {db_path}  ✓\n")
    return row_count
def install_kaggle_cli():
    print("[4/5] Downloading unstructured medicines dataset...")
    medicine_csv = None
    try:
        print("  Trying kaggle CLI...")
        dl_dir = UNSTRUCTURED_DIR / "_download"
        dl_dir.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            ["kaggle", "datasets", "download", KAGGLE_DATASET,
             "-p", str(dl_dir), "--unzip"],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            stderr_lower = result.stderr.lower()
            if "404" in stderr_lower or "not found" in stderr_lower:
                raise RuntimeError(
                    f"Dataset not found. Check that '{KAGGLE_DATASET}' is correct."
                )
            if "401" in stderr_lower or "unauthorized" in stderr_lower or "403" in stderr_lower:
                raise RuntimeError(
                    "Kaggle authentication failed. Set up ~/.kaggle/kaggle.json"
                )
            if "not found" in result.stderr.lower() or "no such file" in result.stderr.lower():
                print("  kaggle CLI not found, installing...")
                if install_kaggle_cli():
                    result = subprocess.run(
                        ["kaggle", "datasets", "download", KAGGLE_DATASET,
                         "-p", str(dl_dir), "--unzip"],
                        capture_output=True, text=True, timeout=120,
                    )
            if result.returncode != 0:
                raise RuntimeError(f"kaggle CLI failed: {result.stderr.strip()}")
        print(f"  Download output: {result.stdout.strip() or result.stderr.strip()}")
        for root, dirs, files in os.walk(dl_dir):
            for f in files:
                if f.endswith(".csv"):
                    medicine_csv = str(Path(root) / f)
                    break
            if medicine_csv:
                break
        if medicine_csv:
            print(f"  Found CSV: {medicine_csv}")
    except Exception as e:
        print(f"  kaggle CLI failed: {e}")
    if not medicine_csv:
        try:
            print("  Trying kagglehub fallback...")
            import kagglehub
            download_path = kagglehub.dataset_download(KAGGLE_DATASET)
            print(f"  Downloaded to: {download_path}")
            for root, dirs, files in os.walk(download_path):
                for f in files:
                    if f.endswith(".csv"):
                        medicine_csv = str(Path(root) / f)
                        break
                if medicine_csv:
                    break
            if medicine_csv:
                print(f"  Found CSV: {medicine_csv}")
        except Exception as e:
            print(f"  kagglehub failed: {e}")
    if not medicine_csv:
        existing_csvs = list(UNSTRUCTURED_DIR.glob("*.csv"))
        if existing_csvs:
            medicine_csv = str(existing_csvs[0])
            print(f"  Using previously downloaded: {medicine_csv}")
        else:
            print("\n  All download attempts failed.")
            print(f"  Please download manually from:")
            print(f"  https://www.kaggle.com/datasets/{KAGGLE_DATASET}")
            print(f"  Place CSV in: {UNSTRUCTURED_DIR}")
            sys.exit(1)
    return medicine_csv
def process_medicines(csv_path):
    pass
