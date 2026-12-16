import json
from datetime import datetime, timezone
from pathlib import Path

from app import run_scan, scan_state

print("Starting Gift4Card automatic catalog scan...")

run_scan(0)

if scan_state.get("error"):
    raise RuntimeError(scan_state["error"])

if not scan_state.get("done"):
    raise RuntimeError("Catalog scan did not finish")

products = scan_state.get("products", [])

Path("docs").mkdir(exist_ok=True)

result = {
    "updated_at": datetime.now(timezone.utc).isoformat(),
    "count": len(products),
    "products": products
}

with open("docs/catalog.json", "w", encoding="utf-8") as file:
    json.dump(result, file, ensure_ascii=False, indent=2)

print(f"Catalog updated successfully: {len(products)} products")
