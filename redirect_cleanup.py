"""
handle_reconciler.py
Detects returning Shopify products (handle ending in '-1', '-2', etc.) that have an active
redirect on the original handle, and generates two Matrixify-ready CSV files:
  - {supplier}_delete_redirects.csv  → deletes stale redirects
  - {supplier}_fix_handles.csv       → restores original handles
  - reconciler_log_{supplier}_YYYYMMDD_HHMMSS.csv → full audit log of every action

Usage:
  python handle_reconciler.py --supplier supplierA
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from config import SUPPLIERS

REDIRECTS_FILE = "input/redirects.xlsx"


# ── Logging setup ────────────────────────────────────────────────────────────

def setup_logger() -> logging.Logger:
    """Console logger with timestamp and level."""
    logger = logging.getLogger("reconciler")
    logger.setLevel(logging.DEBUG)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))
    logger.addHandler(handler)
    return logger


# ── Audit log ────────────────────────────────────────────────────────────────

class AuditLog:
    """
    Collects one row per product/action and writes a CSV at the end.
    Schema:
      timestamp | product_id | original_handle | broken_handle | suffix_num
      redirect_found | action_redirect | action_handle | notes
    """

    COLUMNS = [
        "timestamp",
        "product_id",
        "original_handle",
        "broken_handle",
        "suffix_num",
        "redirect_found",
        "action_redirect",
        "action_handle",
        "notes",
    ]

    def __init__(self):
        self._rows: list[dict] = []
        self._ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def record(self, **kwargs):
        row = {col: kwargs.get(col, "") for col in self.COLUMNS}
        row["timestamp"] = self._ts
        self._rows.append(row)

    def save(self, path: Path) -> int:
        df = pd.DataFrame(self._rows, columns=self.COLUMNS)
        df.to_csv(path, index=False)
        return len(df)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    # ── CLI ─────────────────────────────────────────────────────────────────
    parser = argparse.ArgumentParser(
        description="Reconcilia handle con suffisso numerico per un supplier."
    )
    parser.add_argument(
        "--supplier",
        required=True,
        choices=SUPPLIERS.keys(),
        help="Codice supplier (es. luxottica, safilo, …)",
    )
    args = parser.parse_args()

    supplier_cfg  = SUPPLIERS[args.supplier]
    products_file = supplier_cfg["file"]                        # backup Shopify del supplier
    supplier_slug = args.supplier                               # prefisso nei nomi file output

    # ── Output directories ───────────────────────────────────────────────────
    # - redirects/ → CSV operativi per Matrixify (stessa cartella output di catalog_diff)
    # - logs/      → audit log timestampato, una cartella su rispetto a output
    output_dir = Path(supplier_cfg["output_file"]).parent.parent  # .../Luxottica/output
    redirects_dir = output_dir / "redirects"  # .../Luxottica/output/redirects
    logs_dir = output_dir.parent / "logs"  # .../Luxottica/logs

    redirects_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    delete_csv  = redirects_dir / f"{supplier_slug}_delete_redirects.csv"
    handles_csv = redirects_dir / f"{supplier_slug}_fix_handles.csv"
    log_csv     = logs_dir / f"reconciler_log_{supplier_slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    log = setup_logger()
    audit = AuditLog()

    # ── Load files ──────────────────────────────────────────────────────────
    log.info(f"Supplier:         {supplier_slug}")
    log.info(f"Loading products  → {products_file}")
    log.info(f"Loading redirects → {REDIRECTS_FILE}")

    try:
        products  = pd.read_excel(products_file)
        redirects = pd.read_excel(REDIRECTS_FILE)
    except FileNotFoundError as e:
        log.error(f"File not found: {e}")
        sys.exit(1)

    # ── Validate columns ────────────────────────────────────────────────────
    for col in ("Handle", "ID"):
        if col not in products.columns:
            log.error(f"Missing column '{col}' in {products_file}. Found: {list(products.columns)}")
            sys.exit(1)
    if "Path" not in redirects.columns:
        log.error(f"Missing column 'Path' in {REDIRECTS_FILE}. Found: {list(redirects.columns)}")
        sys.exit(1)

    log.info(f"Products loaded:  {len(products):,} rows")
    log.info(f"Redirects loaded: {len(redirects):,} rows")

    # ── Candidates: handle ending in -1, -2, -3 … ──────────────────────────
    candidates = products[products["Handle"].str.match(r"^.+-\d+$", na=False)].copy()
    log.info(f"Handles with numeric suffix: {len(candidates):,}")

    candidates["original_handle"] = candidates["Handle"].str.replace(r"-\d+$", "", regex=True)
    candidates["redirect_path"]   = "/products/" + candidates["original_handle"]
    candidates["suffix_num"]      = candidates["Handle"].str.extract(r"-(\d+)$")[0].astype(int)

    # ── Exclude if original_handle already exists as active product ─────────
    # Un handle tipo "ray-ban-1" potrebbe essere legittimo se "ray-ban" esiste ancora.
    active_handles = set(products["Handle"].dropna().values)
    before = len(candidates)
    candidates = candidates[~candidates["original_handle"].isin(active_handles)]
    excluded = before - len(candidates)
    if excluded:
        log.info(f"Excluded {excluded:,} candidate(s): original handle still active as a product")

    # ── Keep only those with an active redirect on original_handle ──────────
    active_redirects = set(redirects["Path"].astype(str).str.strip().values)
    returning = candidates[candidates["redirect_path"].isin(active_redirects)].copy()

    # Log candidates WITHOUT a matching redirect (useful to know)
    no_redirect = candidates[~candidates["redirect_path"].isin(active_redirects)]
    for _, row in no_redirect.iterrows():
        audit.record(
            product_id      = row["ID"],
            original_handle = row["original_handle"],
            broken_handle   = row["Handle"],
            suffix_num      = row["suffix_num"],
            redirect_found  = "NO",
            action_redirect = "none",
            action_handle   = "none",
            notes           = "Numeric suffix but no redirect on original handle — skipped",
        )
    if len(no_redirect):
        log.debug(f"Skipped {len(no_redirect):,} handle(s) with suffix but no matching redirect")

    log.info(f"Returning products found: {len(returning):,}")

    if returning.empty:
        log.info("Nothing to fix.")
        audit.save(log_csv)
        log.info(f"Audit log saved → {log_csv} (0 actions)")
        return

    # ── De-duplicate: if -1 and -2 both exist, keep only the lowest suffix ──
    before_dedup = len(returning)
    returning = (
        returning
        .sort_values("suffix_num")
        .drop_duplicates(subset=["original_handle"], keep="first")
    )
    dupes = before_dedup - len(returning)
    if dupes:
        log.warning(
            f"De-duplicated {dupes:,} row(s): multiple suffixes on the same "
            "original handle — only the lowest suffix was kept"
        )

    # ── Build outputs ───────────────────────────────────────────────────────
    delete_df = pd.DataFrame({
        "Path":    returning["redirect_path"],
        "Target":  "",
        "Command": "DELETE",
    })

    handle_df = pd.DataFrame({
        "ID":      returning["ID"],
        "Handle":  returning["original_handle"],
        "Command": "UPDATE",
    })

    delete_df.to_csv(delete_csv, index=False)
    handle_df.to_csv(handles_csv, index=False)

    log.info(f"Saved → {delete_csv}")
    log.info(f"Saved → {handles_csv}")

    # ── Audit rows for every processed product ──────────────────────────────
    for _, row in returning.iterrows():
        audit.record(
            product_id      = row["ID"],
            original_handle = row["original_handle"],
            broken_handle   = row["Handle"],
            suffix_num      = row["suffix_num"],
            redirect_found  = "YES",
            action_redirect = f"DELETE /products/{row['original_handle']}",
            action_handle   = f"UPDATE → {row['original_handle']}",
            notes           = "",
        )

    n = audit.save(log_csv)
    log.info(f"Audit log saved → {log_csv} ({n} rows total)")

    print()
    print("  ⚠️  Import order in Matrixify:")
    print(f"   1. {delete_csv}   →  Redirects")
    print(f"   2. {handles_csv}  →  Products")
    print()
    print(f"  📋  Full audit log:  {log_csv}")


if __name__ == "__main__":
    main()