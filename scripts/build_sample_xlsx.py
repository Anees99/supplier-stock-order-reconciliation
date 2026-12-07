from pathlib import Path
import csv
from openpyxl import Workbook
root = Path(__file__).resolve().parents[1]
with (root / "sample_data/supplier_inventory.csv").open(newline="", encoding="utf-8") as f:
    rows = list(csv.reader(f))
wb = Workbook(); ws = wb.active; ws.title = "Supplier Stock"
for row in rows: ws.append(row)
wb.save(root / "sample_data/supplier_inventory.xlsx")
print("Created sample_data/supplier_inventory.xlsx")
