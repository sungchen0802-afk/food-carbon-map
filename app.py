from datetime import datetime
import json
from pathlib import Path
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

# 取得專案根目錄，確保無論從哪裡執行都能正確找到 data/ 與 templates/
BASE_DIR = Path(__file__).resolve().parent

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


def load_json(filename: str):
    """讀取 data/ 資料夾下的 JSON 檔案"""
    file_path = BASE_DIR / "data" / filename
    with file_path.open("r", encoding="utf-8") as f:
        return json.load(f)


@app.route("/")
def index():
    """回傳前端主頁（templates/index.html）"""
    return render_template("index.html")


@app.route("/api/foods", methods=["GET"])
def get_foods():
    """取得所有食材碳排係數清單"""
    foods = load_json("foods.json")
    return jsonify({"foods": foods})


@app.route("/api/spots", methods=["GET"])
def get_spots():
    """取得備援惜食據點清單，支援 ?type= 篩選"""
    spot_type = request.args.get("type", "").strip()
    spots = load_json("spots.json")

    if spot_type and spot_type != "全部":
        spots = [s for s in spots if s.get("type") == spot_type]

    return jsonify({"spots": spots})


@app.route("/api/daily-tip", methods=["GET"])
def get_daily_tip():
    """取得今日建議（依日期自動對應，支援 ?index= 切換）"""
    raw_index = request.args.get("index")
    if raw_index is not None and raw_index.isdigit():
        idx = int(raw_index) % len(DAILY_TIPS)
    else:
        day_of_year = datetime.now().timetuple().tm_yday
        idx = day_of_year % len(DAILY_TIPS)

    return jsonify({
        "index": idx,
        "total": len(DAILY_TIPS),
        "tip": DAILY_TIPS[idx]
    })


@app.route("/api/calculate", methods=["POST"])
def calculate_carbon():
    """接收前端勾選的食材與克數，計算總碳排與提供替代建議"""
    payload = request.get_json(silent=True) or {}
    items = payload.get("items", [])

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

    return jsonify({
        "total_co2e": total_co2e,
        "details": details,
        "suggestions": suggestions,
    })


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)