import json
import threading
import time
from datetime import datetime
from io import BytesIO

import requests
from flask import Flask, Response, jsonify, render_template, send_file, request

app = Flask(__name__)

API_BASE = "https://api.gift4card.com/api/"
CATEGORIES_URL = API_BASE + "category/all?home=yes&lang=ar"
CATEGORY_URL = API_BASE + "category/products/{category_id}?lang=ar"

HTTP = requests.Session()
HTTP.headers.update({
    "User-Agent": "Mozilla/5.0 (Android; Gift4Card-Catalog/1.0)",
    "Accept": "application/json, text/plain, */*",
})

state_lock = threading.RLock()
event_condition = threading.Condition(state_lock)
scan_running = False
scan_generation = 0
scan_state = {
    "running": False,
    "done": False,
    "error": None,
    "progress": 0,
    "total": 0,
    "completed": 0,
    "products": [],
    "categories": [],
    "started_at": None,
    "finished_at": None,
}
event_log = []
event_number = 0


def emit(event_type, payload):
    global event_number
    with event_condition:
        event_number += 1
        event_log.append({
            "id": event_number,
            "type": event_type,
            "data": payload,
        })
        event_condition.notify_all()


def api_get(url):
    last_error = None
    for attempt in range(3):
        try:
            response = HTTP.get(url, timeout=40)
            response.raise_for_status()
            return response.json()
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2)
    raise RuntimeError(f"تعذر الاتصال بالـ API: {last_error}")


def unwrap_data(payload):
    if isinstance(payload, dict):
        return payload.get("data", payload)
    return payload


def get_main_categories():
    payload = api_get(CATEGORIES_URL)
    data = unwrap_data(payload)
    if isinstance(data, dict):
        for key in ("categories", "items", "results"):
            if isinstance(data.get(key), list):
                return data[key]
        return []
    return data if isinstance(data, list) else []


def as_list(value):
    return value if isinstance(value, list) else []


def clean_price(product):
    price = product.get("price")
    if price is None or price == "":
        price = product.get("product_currency_price")
    if price is None or price == "":
        return None
    try:
        number = float(price)
        return f"{number:g}"
    except (TypeError, ValueError):
        return str(price)


def truthy_available(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value > 0
    if isinstance(value, str):
        value = value.strip().lower()
        if value in ("", "0", "false", "no", "off", "unavailable",
                     "not available", "out of stock", "sold out", "inactive"):
            return False
        if value in ("1", "true", "yes", "on", "available", "in stock", "active"):
            return True
    return None


def product_is_available(product, price):
    # نفس حقول التوفر التي اعتمدها السكربت السابق، مع إبقاء المنتج في النتائج دائماً.
    availability_fields = (
        "is_available", "available", "availability", "in_stock",
        "stock_status", "product_status", "status"
    )
    for field in availability_fields:
        if field in product:
            result = truthy_available(product.get(field))
            if result is not None:
                return result

    for field in ("stock", "quantity", "qty", "stock_quantity", "available_quantity"):
        if field in product:
            try:
                if float(product[field]) <= 0:
                    return False
            except (TypeError, ValueError):
                pass

    if price is None:
        return False
    return True


def normalize_product(product, category_name, category_id):
    if not isinstance(product, dict):
        return None
    name = (
        product.get("product_name")
        or product.get("name")
        or product.get("title")
        or product.get("product")
        or "منتج بدون اسم"
    )
    price = clean_price(product)
    available = product_is_available(product, price)
    return {
        "name": str(name),
        "price": price if price is not None else "غير متوفر",
        "available": available,
        "availability": "Available" if available else "Not Available",
        "category": str(category_name or ""),
        "category_id": category_id,
    }


def scan_category(category_id, main_name, visited, collected, generation):
    if generation != scan_generation:
        return
    category_id = str(category_id)
    if category_id in visited:
        return
    visited.add(category_id)

    payload = api_get(CATEGORY_URL.format(category_id=category_id))
    data = unwrap_data(payload)
    if isinstance(data, list):
        # بعض واجهات API قد تعيد قائمة مباشرة.
        data = {"products": data, "categories": []}
    if not isinstance(data, dict):
        return

    category_name = data.get("name") or data.get("category_name") or main_name

    for raw_product in as_list(data.get("products")):
        product = normalize_product(raw_product, main_name, category_id)
        if product:
            collected.append(product)
            with state_lock:
                if generation != scan_generation:
                    return
                scan_state["products"].append(product)
            emit("product", product)

    for child in as_list(data.get("categories")):
        if not isinstance(child, dict):
            continue
        child_id = child.get("id") or child.get("category_id")
        if child_id is not None:
            scan_category(child_id, main_name, visited, collected, generation)
            time.sleep(0.10)


def run_scan(generation):
    global scan_running
    try:
        main_categories = get_main_categories()
        if generation != scan_generation:
            return
        with state_lock:
            if generation != scan_generation:
                return
            scan_state["total"] = len(main_categories)
            scan_state["categories"] = main_categories
        emit("started", {"total": len(main_categories)})

        for index, category in enumerate(main_categories, start=1):
            if generation != scan_generation:
                return
            if not isinstance(category, dict):
                continue
            category_id = category.get("id") or category.get("category_id")
            category_name = category.get("name") or category.get("category_name") or f"قسم {index}"
            if category_id is not None:
                emit("category", {"name": category_name, "index": index})
                try:
                    scan_category(category_id, category_name, set(), [], generation)
                except Exception as exc:
                    emit("warning", {
                        "category": category_name,
                        "message": str(exc),
                    })

            with state_lock:
                if generation != scan_generation:
                    return
                scan_state["completed"] = index
                total = max(scan_state["total"], 1)
                scan_state["progress"] = int(index * 100 / total)
                progress = scan_state["progress"]
            emit("progress", {
                "completed": index,
                "total": len(main_categories),
                "percent": progress,
                "category": category_name,
            })

        with state_lock:
            if generation != scan_generation:
                return
            scan_state["done"] = True
            scan_state["running"] = False
            scan_state["finished_at"] = datetime.now().isoformat(timespec="seconds")
            total_products = len(scan_state["products"])
            scan_running = False
        emit("done", {"products": total_products, "percent": 100})
    except Exception as exc:
        with state_lock:
            if generation != scan_generation:
                return
            scan_state["error"] = str(exc)
            scan_state["done"] = True
            scan_state["running"] = False
            scan_running = False
        emit("error", {"message": str(exc)})


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/status")
def status():
    with state_lock:
        return jsonify({
            "running": scan_state["running"],
            "done": scan_state["done"],
            "error": scan_state["error"],
            "progress": scan_state["progress"],
            "total": scan_state["total"],
            "completed": scan_state["completed"],
            "product_count": len(scan_state["products"]),
        })


@app.post("/api/scan")
def start_scan():
    global scan_running, scan_generation, event_log, event_number
    with state_lock:
        if scan_running:
            return jsonify({"ok": False, "message": "الفحص يعمل بالفعل"}), 409
        scan_running = True
        scan_generation += 1
        generation = scan_generation
        scan_state.update({
            "running": True,
            "done": False,
            "error": None,
            "progress": 0,
            "total": 0,
            "completed": 0,
            "products": [],
            "categories": [],
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "finished_at": None,
        })
        event_log = []
        event_number = 0
    threading.Thread(target=run_scan, args=(generation,), daemon=True).start()
    return jsonify({"ok": True, "message": "بدأ الفحص"})


@app.post("/api/reset")
def reset_results():
    """Cancel the current scan generation and clear all cached results."""
    global scan_running, scan_generation, event_log, event_number
    with state_lock:
        scan_generation += 1  # Any older worker exits at its next checkpoint.
        scan_running = False
        scan_state.update({
            "running": False, "done": False, "error": None,
            "progress": 0, "total": 0, "completed": 0,
            "products": [], "categories": [],
            "started_at": None, "finished_at": None,
        })
        event_log = []
        event_number = 0
    emit("reset", {"ok": True})
    return jsonify({"ok": True, "message": "تم مسح النتائج وإيقاف الفحص الحالي"})


@app.get("/api/events")
def events():
    try:
        last_id = int(request.headers.get("Last-Event-ID", request.args.get("after", "0")))
    except ValueError:
        last_id = 0

    def stream():
        nonlocal last_id
        while True:
            with event_condition:
                pending = [item for item in event_log if item["id"] > last_id]
                if not pending and scan_state["running"]:
                    event_condition.wait(timeout=15)
                    pending = [item for item in event_log if item["id"] > last_id]
                is_done = scan_state["done"]
            if pending:
                for item in pending:
                    last_id = item["id"]
                    payload = json.dumps(item["data"], ensure_ascii=False)
                    yield f"id: {item['id']}\nevent: {item['type']}\ndata: {payload}\n\n"
            elif is_done:
                yield "event: close\ndata: {}\n\n"
                break
            else:
                yield ": keep-alive\n\n"

    return Response(stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/products")
def products():
    with state_lock:
        return jsonify(scan_state["products"])


@app.get("/api/export/json")
def export_json():
    with state_lock:
        data = list(scan_state["products"])
    raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8-sig")
    return send_file(BytesIO(raw), mimetype="application/json",
                     as_attachment=True, download_name="gift4card.json")


@app.get("/api/export/txt")
def export_txt():
    with state_lock:
        data = list(scan_state["products"])
    lines = ["GIFT4CARD CATALOG", "=" * 50]
    last_category = None
    for item in data:
        if item["category"] != last_category:
            last_category = item["category"]
            lines.extend(["", f"=== {last_category} ==="])
        status_text = "" if item["available"] else " | غير متوفر"
        lines.append(f'{item["name"]} | Price: {item["price"]}{status_text}')
    raw = ("\n".join(lines) + "\n").encode("utf-8-sig")
    return send_file(BytesIO(raw), mimetype="text/plain; charset=utf-8",
                     as_attachment=True, download_name="gift4card.txt")


if __name__ == "__main__":
    # 0.0.0.0 يسمح بفتح اللوحة من متصفح الهاتف على localhost.
    app.run(host="0.0.0.0", port=5000, threaded=True, debug=False)
