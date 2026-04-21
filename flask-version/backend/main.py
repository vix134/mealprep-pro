from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
import json

# ──────────────────────────────────────────────────────────────
# 👇 PASTE YOUR GEMINI API KEY HERE 👇
# Get one at: https://aistudio.google.com/app/apikey
GEMINI_API_KEY = "AIzaSyAsMiJS8TFL9PJaQaJLyeXWiPeDGSoG6_A"
# ──────────────────────────────────────────────────────────────

app = Flask(__name__)
CORS(app)  # allow the frontend to call us from localhost:5500

if GEMINI_API_KEY == "PASTE_YOUR_KEY_HERE":
    print("\n⚠️  WARNING: You haven't added your API key yet!")
    print("   Open main.py and replace PASTE_YOUR_KEY_HERE with your real key.")
    print("   Get one free at https://aistudio.google.com/app/apikey\n")

with open("nutrition_db.json", "r") as f:
    nutrition_db = json.load(f)


@app.route("/")
def root():
    return {"message": "MealPrep Pro API is running"}


@app.route("/meals")
def get_meals():
    return {"meals": nutrition_db["meals"]}


@app.route("/meals/<category>")
def get_meals_by_category(category):
    meals = [m for m in nutrition_db["meals"] if m["category"] == category]
    return {"meals": meals}


@app.route("/generate-plan", methods=["POST"])
def generate_meal_plan():
    p = request.get_json() or {}

    # Basic validation
    if not p.get("trainingDays"):
        return jsonify({"detail": "Select at least one training day"}), 400
    if not p.get("age") or p["age"] < 15 or p["age"] > 120:
        return jsonify({"detail": "Valid age required (15-120)"}), 400

    if GEMINI_API_KEY == "PASTE_YOUR_KEY_HERE":
        return jsonify({"detail": "API key not configured. Open backend/main.py and paste your Gemini API key."}), 500

    training_days_str = ", ".join(p.get("trainingDays", [])) or "Not specified"
    meals_list = "\n".join(
        f"- {m['name']}: {m['calories']}cal | P:{m['protein']}g C:{m['carbs']}g F:{m['fat']}g | {m['description']}"
        for m in nutrition_db["meals"]
    )

    prompt = f"""You are a professional nutritionist and fitness coach. Create a detailed 7-day personalized meal plan for this client.

CLIENT PROFILE:
- Age: {p.get('age')}, Gender: {p.get('gender')}
- Height: {p.get('height')}, Current Weight: {p.get('weight')}
- Target Weight: {p.get('targetWeight')}, Target Body Fat: {p.get('targetFat')}%
- Goal Speed: {p.get('speed')}
- Activity Level: {p.get('activityLevel')}
- Resistance Training: {p.get('trainingFrequency')}x/week on {training_days_str}
- Gym Access: {p.get('gymAccess')}{f" ({p.get('gymName')})" if p.get('gymName') else ''}
- Sports/Activities: {p.get('sports') or 'None'}
- Allergies: {p.get('allergies') or 'None'}
- Foods to Avoid: {p.get('disliked') or 'None'}
- Daily Cooking Time: {p.get('cookTime')}

AVAILABLE MEALS DATABASE:
{meals_list}

Create a 7-day meal plan that:
1. Respects ALL allergies and food preferences
2. Matches their cooking time constraints
3. Supports their fitness goals and training schedule
4. Uses meals from the database above
5. Shows macros for each meal

Format EXACTLY like this for each day:

DAY 1 (Monday):
BREAKFAST: [Meal Name] - Calories: XXX | Protein: XXXg | Carbs: XXXg | Fat: XXXg
LUNCH: [Meal Name] - Calories: XXX | Protein: XXXg | Carbs: XXXg | Fat: XXXg
DINNER: [Meal Name] - Calories: XXX | Protein: XXXg | Carbs: XXXg | Fat: XXXg
Daily Totals: XXXcal | XXXg protein | XXXg carbs | XXXg fat

Continue for all 7 days. At the end, provide 2-3 sentences of coaching feedback on how this plan supports their specific goals and training schedule."""

    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}",
            headers={"Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.7, "maxOutputTokens": 2500},
            },
            timeout=30,
        )

        if r.status_code != 200:
            return jsonify({"detail": f"Gemini API error: {r.text}"}), r.status_code

        data = r.json()
        meal_plan = data["candidates"][0]["content"]["parts"][0]["text"]
        return jsonify({"success": True, "meal_plan": meal_plan, "profile": p})

    except requests.exceptions.ConnectionError:
        return jsonify({"detail": "Cannot reach Gemini API. Check your internet connection or network firewall."}), 500
    except requests.exceptions.Timeout:
        return jsonify({"detail": "Gemini API timed out after 30 seconds."}), 504
    except Exception as e:
        return jsonify({"detail": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
