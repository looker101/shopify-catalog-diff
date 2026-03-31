# 🗂️ Shopify Catalog Diff

A Python toolkit for keeping your Shopify store clean: identify obsolete products supplier by supplier, archive them as Draft, set up redirects, and permanently delete them — all via CSV imports with Matrixify.

---

## The Problem

When a supplier discontinues products, those pages stay live on your Shopify store with zero inventory. This toolkit automates the full cleanup lifecycle:

1. Detect obsolete products by comparing your Shopify catalog against each supplier's item master
2. Archive them as Draft so Shopify auto-creates redirects
3. Fix handle conflicts caused by the import of new products
4. Redirect draft URLs to the relevant collection page
5. Permanently delete the draft products

---

## Requirements & Installation

**Python 3.10+**

```bash
pip install pandas openpyxl
```

---

## Configuration

Edit `config.py` before running any script.

Set `BASE_DIR` to the folder where your input/output files live:

```python
BASE_DIR = "/path/to/your/data"
```

Then configure each supplier entry:

```python
SUPPLIERS = {
    "supplier_a": {
        "file":          os.path.join(BASE_DIR, "supplier_a_shopify_backup.xlsx"),
        "supplier_file": os.path.join(BASE_DIR, "supplier_a_item_master.xlsx"),
        "output_file":   os.path.join(BASE_DIR, "supplier_a_catalog_diff.csv"),
        "barcode_col":   "UPC",   # column name in the supplier's item master
        "usecols":       ["UPC"]
    },
}
```

To add a new supplier, add a new entry to `SUPPLIERS` — no changes to the scripts required.

---

## Script 1 — `catalog_diff.py`

Compares your Shopify backup against the supplier's item master and outputs a Matrixify-ready CSV to set obsolete products to **Draft**.

### How it works

1. Reads the Shopify product backup and the supplier's item master
2. Normalizes barcodes (strips `.0`, `nan`, etc.)
3. Filters out products with inventory > 0 (still in stock = keep active)
4. Identifies products not present in the supplier's catalog (left merge on barcode)
5. Adds `Status = "Draft"` and `Command = "UPDATE"`
6. Adds a `URL` column (useful for crawling with Screaming Frog)
7. Saves the output CSV to `output_file` defined in `config.py`

### Usage

```bash
python catalog_diff.py --supplier supplier_a
```

### Full workflow

**Step 1 — Export from Shopify**
Export your products via Matrixify and save it as your Shopify backup file.

**Step 2 — Run the script**
```bash
python catalog_diff.py --supplier supplier_a
```

**Step 3 — Sanity check the CSV**
Before importing, open the output CSV and verify:
- The number of rows looks reasonable
- No actively sold products ended up in the list by mistake

**Step 4 — Import into Shopify via Matrixify**
Import the CSV → Matrixify will set all listed products to **Draft**.
Shopify will automatically create a redirect for each drafted product URL.

**Step 5 — Verify with Screaming Frog**
Crawl the `URL` column from the output CSV.
All drafted products should return **404** (Screaming Frog follows redirect chains and reports the final destination).

**Step 6 — Set up redirects via Easy Redirect**
For each drafted product, create a redirect from the product page to the relevant collection page.

Example: `/products/brand-model-123` → `/collections/brand`

Easy Redirect is a [Shopify App](https://apps.shopify.com/easy-redirects) that allows bulk redirect management.

**Step 7 — Verify redirects with Screaming Frog**
Re-crawl the same URL list.
All pages should now return **301** instead of 404.

---

## Script 2 — `handle_reconciler.py`

When you import new products into Shopify, some may receive a numeric suffix on their handle (e.g. `brand-model-123-1`) because Shopify treats the original handle as occupied by an active redirect. This script detects those conflicts and generates two Matrixify-ready CSV files to fix them.

### How it works

1. Detects products with handles ending in `-1`, `-2`, etc.
2. Checks whether the original handle has an active redirect
3. Generates two CSV files:
   - `{supplier}_delete_redirects.csv` → deletes the stale redirect
   - `{supplier}_fix_handles.csv` → restores the original handle
4. Saves a timestamped audit log to `logs/`

### Usage

```bash
python handle_reconciler.py --supplier supplier_a
```

### Required input files

| File | Source |
|------|--------|
| Shopify product backup | Fresh export from Matrixify after importing new products |
| `input/redirects.xlsx` | Fresh export of all redirects from Matrixify |

> ⚠️ Always export fresh files **after** the new product import, not before.

### Full workflow

**Step 1 — Export fresh files from Shopify**
After importing new products, export:
- Products → save as your supplier backup file (defined in `config.py`)
- Redirects → save as `input/redirects.xlsx`

**Step 2 — Run the script**
```bash
python handle_reconciler.py --supplier supplier_a
```

**Step 3 — Import into Matrixify (order is critical)**

> ⚠️ Import order matters. If you reverse it, Shopify will re-assign the `-1` suffix.

1. **First** → import `{supplier}_delete_redirects.csv` (Redirects sheet)
2. **Second** → import `{supplier}_fix_handles.csv` (Products sheet)

After import, Shopify automatically creates a new redirect from the old `-1` URL to the restored handle, so no SEO risk from any previously indexed suffixed URLs.

---

## Script 3 — Final deletion (manual step via Matrixify)

Once redirects are in place and verified, you can permanently delete the draft products.

**Step 1 — Modify the output CSV from `catalog_diff.py`**
Open the CSV and change the `Command` column from `UPDATE` to `DELETE`.

**Step 2 — Import into Matrixify**
Import the modified CSV → Matrixify will permanently delete all listed products from Shopify.

---

## Logs

Both scripts write logs to a `logs/` folder:

- `catalog_diff.log` — timestamped run log for `catalog_diff.py`
- `reconciler_log_{supplier}_{timestamp}.csv` — full audit log for each `handle_reconciler.py` run

---

## Adding a New Supplier

1. Add a new entry to `SUPPLIERS` in `config.py`
2. Run the scripts with `--supplier your_new_supplier`

No changes to `catalog_diff.py` or `handle_reconciler.py` are needed.