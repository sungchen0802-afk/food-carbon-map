from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
from flask import Flask, jsonify, render_template, request

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None

app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

DAILY_TIPS = [
    {
        "title": "今晚來一份「友善／i珍食」晚餐吧！",
        "detail": "傍晚 17:00 後或晚間 20:00 後前往鄰近超商留意即期鮮食優惠，既能省荷包，也能減少可食食物浪費。",
        "action": "前往左側地圖篩選「7-11 i珍食」或「全家友善食光」據點"
    },
    {
        "title": "用「植物性蛋白」替換一餐紅肉",
        "detail": "牛肉與羊肉的碳排放係數明顯高於豆製品與禽肉；將其中一餐主菜改為板豆腐、豆干或雞肉，能有效降低當日飲食碳足跡。",
        "action": "在右側勾選「板豆腐／豆干」與「雞肉」試算對比"
    },
    {
        "title": "先估份量再盛飯，減少餐盤剩食",
        "detail": "食物浪費不只浪費食材本身，還包含栽種、冷鏈運輸與烹調過程的隱形碳排。先取適量、不夠再添，是日常最直接的減碳習慣。",
        "action": "記錄今日三餐克數，觀察雷達圖分布"
    },
    {
        "title": "優先挑選「在地當季」蔬果與主食",
        "detail": "選擇當季蔬果與地瓜、雜糧等主食，可減少長途運輸與溫室栽培能耗，讓三餐更清爽也更永續。",
        "action": "切換至「蔬果」或「主食」分類挑選食材"
    },
    {
        "title": "善用超商 App 搭配地圖查詢即期品",
        "detail": "出發前先在地圖確認距離最近的 7-11 或全家門市位置，搭配超商 App 查看即時剩餘鮮食，精準惜食不撲空。",
        "action": "點擊左側地圖上的超商圓點查看優惠時段"
    }
]


def is_postgres() -> bool:
    return bool(DATABASE_URL and psycopg2 is not None)


def get_db_connection():
    """取得資料庫連線：雲端有 DATABASE_URL 用 PostgreSQL，本機沒設定則用 SQLite"""
    if is_postgres():
        db_url = DATABASE_URL
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql://", 1)
        return psycopg2.connect(db_url, cursor_factory=RealDictCursor)
    conn = sqlite3.connect(BASE_DIR / "eco_food.db")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """初始化三餐紀錄表與減碳狀態表"""
    conn = get_db_connection()
    cur = conn.cursor()
    if is_postgres():
        cur.execute("""
            CREATE TABLE IF NOT EXISTS meal_logs (
                id SERIAL PRIMARY KEY,
                record_time TEXT NOT NULL,
                meal_type TEXT NOT NULL,
                details_json TEXT NOT NULL,
                total_co2e DOUBLE PRECISION NOT NULL
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_stats (
                id INTEGER PRIMARY KEY,
                eco_points INTEGER NOT NULL DEFAULT 0,
                rescue_count INTEGER NOT NULL DEFAULT 0
            );
        """)
        cur.execute("""
            INSERT INTO user_stats (id, eco_points, rescue_count)
            VALUES (1, 0, 0)
            ON CONFLICT (id) DO NOTHING;
        """)
    else:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS meal_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_time TEXT NOT NULL,
                meal_type TEXT NOT NULL,
                details_json TEXT NOT NULL,
                total_co2e REAL NOT NULL
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_stats (
                id INTEGER PRIMARY KEY,
                eco_points INTEGER NOT NULL DEFAULT 0,
                rescue_count INTEGER NOT NULL DEFAULT 0
            );
        """)
        cur.execute("""
            INSERT OR IGNORE INTO user_stats (id, eco_points, rescue_count)
            VALUES (1, 0, 0);
        """)
    conn.commit()
    cur.close()
    conn.close()


init_db()


def load_json(filename: str):
    file_path = BASE_DIR / "data" / filename
    with file_path.open("r", encoding="utf-8") as f:
        return json.load(f)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/foods", methods=["GET"])
def get_foods():
    return jsonify({"foods": load_json("foods.json")})


@app.route("/api/spots", methods=["GET"])
def get_spots():
    spot_type = request.args.get("type", "").strip()
    spots = load_json("spots.json")
    if spot_type and spot_type != "全部":
        spots = [s for s in spots if s.get("type") == spot_type]
    return jsonify({"spots": spots})


@app.route("/api/daily-tip", methods=["GET"])
def get_daily_tip():
    raw_index = request.args.get("index")
    if raw_index is not None and raw_index.isdigit():
        idx = int(raw_index) % len(DAILY_TIPS)
    else:
        day_of_year = datetime.now().timetuple().tm_yday
        idx = day_of_year % len(DAILY_TIPS)
    return jsonify({"index": idx, "total": len(DAILY_TIPS), "tip": DAILY_TIPS[idx]})


@app.route("/api/state", methods=["GET"])
def get_shared_state():
    """從資料庫讀取減碳值、打卡次數與歷史三餐紀錄"""
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("SELECT eco_points, rescue_count FROM user_stats WHERE id = 1")
    stats = cur.fetchone() or {"eco_points": 0, "rescue_count": 0}

    cur.execute("SELECT id, record_time, meal_type, details_json, total_co2e FROM meal_logs ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    logs = []
    for r in rows:
        logs.append({
            "id": r["id"],
            "datetime": r["record_time"],
            "mealType": r["meal_type"],
            "details": json.loads(r["details_json"]),
            "total_co2e": float(r["total_co2e"])
        })

    return jsonify({
        "ecoPoints": int(stats["eco_points"]),
        "rescueCount": int(stats["rescue_count"]),
        "mealLogs": logs,
        "dbMode": "PostgreSQL" if is_postgres() else "SQLite"
    })


@app.route("/api/rescue", methods=["POST"])
def add_rescue_checkin():
    """惜食打卡並更新資料庫"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        UPDATE user_stats
        SET eco_points = eco_points + 25, rescue_count = rescue_count + 1
        WHERE id = 1
    """)
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/calculate", methods=["POST"])
def calculate_carbon():
    """計算碳排並寫入資料庫"""
    payload = request.get_json(silent=True) or {}
    items = payload.get("items", [])
    meal_type = str(payload.get("mealType", "午餐")).strip() or "午餐"
    record_time = str(payload.get("datetime", "")).strip()
    if not record_time:
        record_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    foods = load_json("foods.json")
    foods_map = {f["id"]: f for f in foods}

    total_co2e = 0.0
    details = []
    suggestions = []

    for item in items:
        food_id = item.get("id")
        try:
            grams = float(item.get("grams", 0))
        except (TypeError, ValueError):
            continue

        food = foods_map.get(food_id)
        if not food or grams <= 0:
            continue

        co2e = round((grams / 100.0) * float(food["co2e_per_100g"]), 3)
        total_co2e = round(total_co2e + co2e, 3)

        details.append({
            "id": food_id,
            "name": food["name"],
            "category": food["category"],
            "grams": grams,
            "co2e": co2e,
        })

        if float(food["co2e_per_100g"]) >= 1.0 and food.get("alt"):
            suggestions.append(
                f"{food['name']}碳排較高，建議可改為「{food['alt']}」。"
            )

    if details:
        conn = get_db_connection()
        cur = conn.cursor()
        placeholder = "%s" if is_postgres() else "?"
        cur.execute(
            f"INSERT INTO meal_logs (record_time, meal_type, details_json, total_co2e) VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder})",
            (record_time, meal_type, json.dumps(details, ensure_ascii=False), total_co2e)
        )
        cur.execute("UPDATE user_stats SET eco_points = eco_points + 10 WHERE id = 1")
        conn.commit()
        cur.close()
        conn.close()

    return jsonify({
        "total_co2e": total_co2e,
        "details": details,
        "suggestions": suggestions,
    })


@app.route("/api/logs/<int:log_id>", methods=["DELETE"])
def delete_meal_log(log_id: int):
    """刪除單筆三餐紀錄"""
    conn = get_db_connection()
    cur = conn.cursor()
    placeholder = "%s" if is_postgres() else "?"
    cur.execute(f"DELETE FROM meal_logs WHERE id = {placeholder}", (log_id,))
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/logs", methods=["DELETE"])
def clear_all_logs():
    """清空所有三餐紀錄"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM meal_logs")
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)