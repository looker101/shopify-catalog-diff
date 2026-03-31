import os

# ─── Base directory ──────────────────────────────────────
# Set this to the folder where your input/output files are stored
BASE_DIR = "/path/to/your/data"

SUPPLIERS = {
    "supplier_a": {
        "file":          os.path.join(BASE_DIR, "supplier_a_shopify_backup.xlsx"),
        "supplier_file": os.path.join(BASE_DIR, "supplier_a_item_master.xlsx"),
        "output_file":   os.path.join(BASE_DIR, "supplier_a_catalog_diff.csv"),
        "barcode_col":   "UPC",       # column name in supplier's item master
        "usecols":       ["UPC"]
    },
    "supplier_b": {
        "file":          os.path.join(BASE_DIR, "supplier_b_shopify_backup.xlsx"),
        "supplier_file": os.path.join(BASE_DIR, "supplier_b_item_master.xlsx"),
        "output_file":   os.path.join(BASE_DIR, "supplier_b_catalog_diff.csv"),
        "barcode_col":   "Upc",       # column name may vary per supplier
        "usecols":       ["Upc"]
    }
}