import pandas as pd
import argparse
import logging
from pathlib import Path
from config import SUPPLIERS

# ─── Argparse ───────────────────────────────────────────
# Deve venire prima del logging perché il path del log dipende dal supplier scelto
parser = argparse.ArgumentParser(description="Find obsolete items")
parser.add_argument("--supplier", required=True, choices=SUPPLIERS.keys())

# Legge quello che hai scritto nel terminale e lo salva in args
# Es: --supplier luxottica → args.supplier = "luxottica"
args = parser.parse_args()
# Usa il nome del supplier per prendere la configurazione giusta dal dizionario
# Es: SUPPLIERS["luxottica"] → file, barcode_col, output_file...
config = SUPPLIERS[args.supplier]

# ─── Logging ───────────────────────────────────────────
# Il log va nella cartella logs/ del supplier, stessa logica di handle_reconciler.py
logs_dir = Path(config["output_file"]).parent.parent.parent / "logs"
logs_dir.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    filename=logs_dir / "catalog_diff.log",
    level=logging.INFO,
    format="%(asctime)s — %(levelname)s — %(message)s"
)
# ─── Lettura file ────────────────────────────────────────
logging.info(f"Supplier selezionato: {args.supplier}")
logging.info(f"Lettura backup: {config['file']}")
looker = pd.read_excel(config["file"])

logging.info(f"Lettura file fornitore: {config['supplier_file']}")

if args.supplier == "safilo":
    item_master = pd.read_csv(config["supplier_file"], sep=";", encoding="utf-8", usecols=config["usecols"])
else:
    item_master = pd.read_excel(config["supplier_file"], usecols=config["usecols"])

# ─── Funzioni ────────────────────────────────────────────
def set_barcode_as_string(barcode):
    return barcode.astype(str).str.replace(".0", "", regex=False).str.replace("nan", "", regex=False)

def getting_columns(df: pd.DataFrame) -> pd.DataFrame:
    col = ["ID", "Handle", "Variant ID", "Variant Barcode", "Vendor"]
    inventory_columns = [c for c in df.columns if c.startswith("Inventory Available: ")]
    col.extend(inventory_columns)
    return df[col].copy()

def normalize_barcodes(df_looker: pd.DataFrame, df_item: pd.DataFrame, barcode_col: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    df_looker = df_looker.copy()
    df_item   = df_item.copy()
    df_looker["Variant Barcode"] = set_barcode_as_string(df_looker["Variant Barcode"])
    df_item[barcode_col]         = set_barcode_as_string(df_item[barcode_col])
    return df_looker, df_item

def merge_dfs(df_looker: pd.DataFrame, df_item: pd.DataFrame, barcode_col: str) -> pd.DataFrame:
    merged_df = df_looker.merge(df_item, how="left", left_on="Variant Barcode", right_on=barcode_col, indicator=True)
    return merged_df[merged_df["_merge"] == "left_only"].copy()

def keep_only_items_not_available(df: pd.DataFrame) -> pd.DataFrame:
    inventory_columns = [c for c in df.columns if c.startswith("Inventory Available: ")]
    mask = (df[inventory_columns] > 0).any(axis=1)
    return df[~mask].copy()

def apply_all_functions(df_looker: pd.DataFrame, df_item: pd.DataFrame, barcode_col: str) -> pd.DataFrame:
    df_looker = getting_columns(df_looker)
    df_looker, df_item = normalize_barcodes(df_looker, df_item, barcode_col)
    df_looker = keep_only_items_not_available(df_looker)
    return merge_dfs(df_looker, df_item, barcode_col)

# ─── Esecuzione ──────────────────────────────────────────
try:
    merged_df = apply_all_functions(looker, item_master, config["barcode_col"])
    merged_df["Status"] = "Draft"
    merged_df["Command"] = "UPDATE"
    merged_df["URL"] = "https://your_store_shopify.com/products/" + merged_df["Handle"]
    merged_df = merged_df.drop(columns=["_merge", config["barcode_col"]])
    merged_df.to_csv(config["output_file"], index=False)
    logging.info(f"Prodotti obsoleti trovati: {len(merged_df)}")
    logging.info(f"Output salvato in: {config['output_file']}")
    print(f"Done! — {len(merged_df)} obsolete products found!")
except Exception as e:
    logging.error(f"Errore durante l'esecuzione: {e}")
    raise