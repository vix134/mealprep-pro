from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
import json
import re
import random

app = Flask(__name__)
CORS(app)

with open("nutrition_db.json", "r") as f:
    nutrition_db = json.load(f)

MEALS = nutrition_db["meals"]


# ==============================================================
# CALORIE / MACRO TARGETING
# ==============================================================

ACTIVITY_MULTIPLIER = {
    "Sedentary (desk job)": 1.2,
    "Lightly Active": 1.375,
    "Moderately Active": 1.55,
    "Very Active": 1.725,
    "Athlete": 1.9,
}

SPEED_ADJUST = {
    "Slow & Sustainable": 200,
    "Moderate": 400,
    "Aggressive": 600,
}


def parse_weight_lbs(w):
    """Extract a number of pounds from strings like '180', '180 lbs', '82kg'."""
    if not w:
        return 160
    s = str(w).lower()
    num = re.search(r"[\d.]+", s)
    if not num:
        return 160
    n = float(num.group())
    if "kg" in s:
        n = n * 2.2046
    return n


def parse_height_inches(h):
    """Extract inches from strings like '5'10\"', '5ft10', '178cm'."""
    if not h:
        return 68
    s = str(h).lower()
    if "cm" in s:
        num = re.search(r"[\d.]+", s)
        return float(num.group()) / 2.54 if num else 68
    feet = re.search(r"(\d+)\s*(?:'|ft|feet)", s)
    inches = re.search(r"(\d+)\s*(?:\"|in|inches)", s)
    total = 0
    if feet:
        total += int(feet.group(1)) * 12
    if inches:
        total += int(inches.group(1))
    if total == 0:
        # Try bare number like "5'10"
        nums = re.findall(r"\d+", s)
        if len(nums) >= 2:
            total = int(nums[0]) * 12 + int(nums[1])
        elif len(nums) == 1:
            total = int(nums[0])
    return total or 68


def calc_targets(profile):
    """Compute daily calorie & macro targets using Mifflin-St Jeor + activity multiplier."""
    age = profile.get("age", 25)
    gender = (profile.get("gender") or "").lower()
    weight_lbs = parse_weight_lbs(profile.get("weight"))
    target_lbs = parse_weight_lbs(profile.get("targetWeight"))
    weight_kg = weight_lbs / 2.2046
    height_in = parse_height_inches(profile.get("height"))
    height_cm = height_in * 2.54

    # Mifflin-St Jeor BMR
    if "male" in gender and "female" not in gender:
        bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age + 5
    else:
        bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age - 161

    activity = ACTIVITY_MULTIPLIER.get(profile.get("activityLevel"), 1.55)
    tdee = bmr * activity

    # Surplus or deficit
    adjust = SPEED_ADJUST.get(profile.get("speed"), 300)
    if target_lbs > weight_lbs:
        calorie_target = tdee + adjust
    elif target_lbs < weight_lbs:
        calorie_target = tdee - adjust
    else:
        calorie_target = tdee

    calorie_target = int(round(calorie_target / 50) * 50)  # round to nearest 50

    # Macros: 1g protein per lb of target weight, 25% fat, rest carbs
    protein_g = int(round(target_lbs))
    fat_g = int(round((calorie_target * 0.25) / 9))
    carbs_g = int(round((calorie_target - (protein_g * 4 + fat_g * 9)) / 4))
    carbs_g = max(carbs_g, 100)

    return {
        "calories": calorie_target,
        "protein": protein_g,
        "carbs": carbs_g,
        "fat": fat_g,
        "tdee": int(round(tdee)),
        "bmr": int(round(bmr)),
    }


# ==============================================================
# MEAL PLAN BUILDER
# ==============================================================

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def meals_by_category(category, exclude_names=None):
    exclude_names = exclude_names or set()
    return [m for m in MEALS if m["category"] == category and m["name"] not in exclude_names]


# Allergen -> list of related terms to also block. Conservative on purpose:
# for nut allergies, we block all nuts because cross-contamination is common and
# specific seed mixes (trail mix etc.) often contain traces.
ALLERGEN_EXPANSIONS = {
    "peanut":   ["peanut", "groundnut", "arachis", "trail mix", "mixed nuts", "nut butter"],
    "peanuts":  ["peanut", "groundnut", "arachis", "trail mix", "mixed nuts", "nut butter"],
    "tree nut": ["almond", "cashew", "pecan", "walnut", "pistachio", "hazelnut", "macadamia", "brazil nut", "pine nut", "trail mix", "mixed nuts", "nut butter"],
    "tree nuts":["almond", "cashew", "pecan", "walnut", "pistachio", "hazelnut", "macadamia", "brazil nut", "pine nut", "trail mix", "mixed nuts", "nut butter"],
    "nut":      ["peanut", "almond", "cashew", "pecan", "walnut", "pistachio", "hazelnut", "macadamia", "trail mix", "mixed nuts", "nut butter", "groundnut"],
    "nuts":     ["peanut", "almond", "cashew", "pecan", "walnut", "pistachio", "hazelnut", "macadamia", "trail mix", "mixed nuts", "nut butter", "groundnut"],
    "shellfish":["shrimp", "crab", "lobster", "clam", "mussel", "oyster", "scallop", "prawn", "crawfish", "langoustine"],
    "shrimp":   ["shrimp", "prawn"],
    "fish":     ["salmon", "tuna", "cod", "tilapia", "halibut", "mackerel", "sardine", "anchovy", "trout", "bass"],
    "dairy":    ["milk", "cheese", "yogurt", "greek yogurt", "cottage cheese", "whey", "butter", "cream", "feta", "parmesan", "mozzarella"],
    "lactose":  ["milk", "cheese", "yogurt", "greek yogurt", "cottage cheese", "whey", "butter", "cream", "feta", "parmesan", "mozzarella"],
    "milk":     ["milk", "cheese", "yogurt", "greek yogurt", "cottage cheese", "whey", "butter", "cream", "feta", "parmesan", "mozzarella"],
    "gluten":   ["wheat", "bread", "toast", "pasta", "noodle", "soba", "flour", "cracker", "granola", "oat", "tortilla", "wrap", "pancake"],
    "wheat":    ["wheat", "bread", "toast", "pasta", "noodle", "flour", "cracker", "tortilla", "wrap", "pancake"],
    "egg":      ["egg"],
    "eggs":     ["egg"],
    "soy":      ["soy", "tofu", "edamame", "soba", "soybean", "tempeh", "tamari"],
    "soya":     ["soy", "tofu", "edamame", "soba", "soybean", "tempeh", "tamari"],
    "beef":     ["beef", "steak", "sirloin", "flank"],
    "pork":     ["pork", "bacon", "ham", "sausage", "prosciutto"],
    "chicken":  ["chicken"],
    "sesame":   ["sesame", "tahini"],
}


def filter_allergies(meals, allergies_str, disliked_str):
    """Drop meals whose text mentions an allergen/disliked food (or any related term)."""
    raw_terms = []
    for s in [allergies_str or "", disliked_str or ""]:
        raw_terms += [b.strip().lower() for b in re.split(r"[,;/]", s) if b.strip()]
    if not raw_terms:
        return meals

    # Expand each raw term using the allergen map, otherwise just use the raw term
    blockers = set()
    for term in raw_terms:
        term_clean = term.replace(".", "").strip()
        if term_clean in ALLERGEN_EXPANSIONS:
            for expanded in ALLERGEN_EXPANSIONS[term_clean]:
                blockers.add(expanded.lower())
        else:
            blockers.add(term_clean)

    def ok(m):
        text = (m["name"] + " " + m.get("description", "")).lower()
        return not any(b in text for b in blockers)

    filtered = [m for m in meals if ok(m)]
    # If filter nukes everything, fall back to unfiltered so we don't crash
    return filtered if filtered else meals


def pick_best_meal(candidates, target_cal, used_recently):
    """Pick a meal close to target_cal, preferring ones not used recently."""
    if not candidates:
        return None
    fresh = [m for m in candidates if m["name"] not in used_recently] or candidates
    fresh.sort(key=lambda m: abs(m["calories"] - target_cal))
    return fresh[0]


def build_meal_plan(profile, targets):
    allergies = profile.get("allergies")
    disliked = profile.get("disliked")
    breakfasts = filter_allergies(meals_by_category("breakfast"), allergies, disliked)
    lunches = filter_allergies(meals_by_category("lunch"), allergies, disliked)
    dinners = filter_allergies(meals_by_category("dinner"), allergies, disliked)
    snacks = filter_allergies(meals_by_category("snack"), allergies, disliked)

    training_days = set(profile.get("trainingDays") or [])
    plan = []
    used = []  # rolling window of last 2 meals to encourage variety

    for day in DAYS:
        is_training = day in training_days
        target = targets["calories"]
        if is_training:
            target = int(target * 1.03)  # slight uptick on training days
        b_target = target * 0.28
        l_target = target * 0.33
        d_target = target * 0.33
        s_target = target * 0.06

        recent = set(used[-4:])
        b = pick_best_meal(breakfasts, b_target, recent)
        l = pick_best_meal(lunches, l_target, recent | {b["name"] if b else ""})
        d = pick_best_meal(dinners, d_target, recent | {b["name"] if b else "", l["name"] if l else ""})
        s = pick_best_meal(snacks, s_target, recent)

        day_meals = [b, l, d]
        # Add a snack only if we're >200cal under target
        total_so_far = sum(m["calories"] for m in day_meals if m)
        if target - total_so_far > 200 and s:
            day_meals.append(s)

        for m in day_meals:
            if m:
                used.append(m["name"])

        totals = {
            "calories": sum(m["calories"] for m in day_meals if m),
            "protein": sum(m["protein"] for m in day_meals if m),
            "carbs": sum(m["carbs"] for m in day_meals if m),
            "fat": sum(m["fat"] for m in day_meals if m),
        }

        plan.append({
            "day": day,
            "isTrainingDay": is_training,
            "meals": [
                {"slot": "breakfast", "meal": b},
                {"slot": "lunch", "meal": l},
                {"slot": "dinner", "meal": d},
            ] + ([{"slot": "snack", "meal": s}] if len(day_meals) == 4 else []),
            "totals": totals,
        })

    return plan


# ==============================================================
# WORKOUT BUILDER
# ==============================================================

# Exercise library keyed by equipment context and split role.
# Each entry: (name, primary muscles, default_sets, default_reps)
EX_LIB = {
    "full_gym": {
        "push": [
            ("Barbell bench press", "chest/triceps", 4, "6-8"),
            ("Overhead press", "shoulders", 3, "6-8"),
            ("Incline dumbbell press", "upper chest", 3, "8-12"),
            ("Cable fly", "chest", 3, "12-15"),
            ("Lateral raise", "shoulders", 3, "12-15"),
            ("Triceps rope pushdown", "triceps", 3, "10-12"),
        ],
        "pull": [
            ("Deadlift", "posterior chain", 4, "3-5"),
            ("Pull-up", "lats/biceps", 4, "6-10"),
            ("Barbell row", "back", 3, "6-8"),
            ("Seated cable row", "mid-back", 3, "10-12"),
            ("Face pull", "rear delts", 3, "12-15"),
            ("Barbell curl", "biceps", 3, "8-12"),
        ],
        "legs": [
            ("Back squat", "quads/glutes", 4, "4-6"),
            ("Romanian deadlift", "hamstrings", 3, "6-8"),
            ("Walking lunge", "quads/glutes", 3, "10 each"),
            ("Leg press", "quads", 3, "10-12"),
            ("Leg curl", "hamstrings", 3, "10-12"),
            ("Standing calf raise", "calves", 4, "10-15"),
        ],
        "upper": [
            ("Bench press", "chest", 4, "5-8"),
            ("Weighted pull-up", "back", 4, "5-8"),
            ("Overhead press", "shoulders", 3, "6-8"),
            ("Chest-supported row", "back", 3, "8-10"),
            ("Incline dumbbell curl", "biceps", 3, "10-12"),
            ("Overhead triceps extension", "triceps", 3, "10-12"),
        ],
        "lower": [
            ("Back squat", "quads/glutes", 4, "5-8"),
            ("Romanian deadlift", "hamstrings", 3, "6-8"),
            ("Bulgarian split squat", "quads/glutes", 3, "8 each"),
            ("Hip thrust", "glutes", 3, "8-10"),
            ("Leg curl", "hamstrings", 3, "10-12"),
            ("Seated calf raise", "calves", 4, "12-15"),
        ],
        "full": [
            ("Back squat", "quads/glutes", 4, "5-8"),
            ("Bench press", "chest", 4, "5-8"),
            ("Barbell row", "back", 3, "6-8"),
            ("Overhead press", "shoulders", 3, "6-8"),
            ("Romanian deadlift", "hamstrings", 3, "6-8"),
            ("Plank", "core", 3, "45s"),
        ],
    },
    "minimal": {
        "push": [("Dumbbell bench press", "chest", 4, "8-10"), ("Dumbbell overhead press", "shoulders", 3, "8-10"), ("Push-up", "chest", 3, "AMRAP"), ("Dumbbell lateral raise", "shoulders", 3, "12-15"), ("Diamond push-up", "triceps", 3, "10-12")],
        "pull": [("Dumbbell row", "back", 4, "8-10 each"), ("Pull-up or inverted row", "back", 4, "6-10"), ("Dumbbell curl", "biceps", 3, "10-12"), ("Reverse fly", "rear delts", 3, "12-15"), ("Dumbbell shrug", "traps", 3, "10-12")],
        "legs": [("Goblet squat", "quads/glutes", 4, "8-10"), ("Dumbbell Romanian deadlift", "hamstrings", 3, "8-10"), ("Reverse lunge", "quads/glutes", 3, "10 each"), ("Dumbbell step-up", "quads", 3, "10 each"), ("Calf raise", "calves", 4, "12-15")],
        "upper": [("Dumbbell bench press", "chest", 4, "8-10"), ("Dumbbell row", "back", 4, "8-10 each"), ("Dumbbell overhead press", "shoulders", 3, "8-10"), ("Dumbbell curl", "biceps", 3, "10-12"), ("Skull crusher", "triceps", 3, "10-12")],
        "lower": [("Goblet squat", "quads", 4, "8-10"), ("Dumbbell Romanian deadlift", "hamstrings", 3, "8-10"), ("Bulgarian split squat", "quads/glutes", 3, "8 each"), ("Glute bridge", "glutes", 3, "10-12"), ("Calf raise", "calves", 4, "12-15")],
        "full": [("Goblet squat", "legs", 4, "8-10"), ("Dumbbell bench press", "chest", 4, "8-10"), ("Dumbbell row", "back", 3, "8-10 each"), ("Dumbbell RDL", "hamstrings", 3, "8-10"), ("Plank", "core", 3, "45s")],
    },
    "bodyweight": {
        "push": [("Push-up", "chest", 4, "AMRAP"), ("Pike push-up", "shoulders", 3, "8-12"), ("Diamond push-up", "triceps", 3, "AMRAP"), ("Decline push-up", "upper chest", 3, "8-12"), ("Dip (on chairs)", "triceps", 3, "AMRAP")],
        "pull": [("Pull-up", "back", 4, "AMRAP"), ("Inverted row", "back", 4, "8-12"), ("Chin-up", "biceps", 3, "AMRAP"), ("Superman hold", "lower back", 3, "30s"), ("Towel row", "back", 3, "10-12")],
        "legs": [("Bodyweight squat", "quads", 4, "15-20"), ("Reverse lunge", "quads/glutes", 3, "10 each"), ("Single-leg glute bridge", "glutes", 3, "10 each"), ("Pistol squat progression", "quads", 3, "5 each"), ("Calf raise", "calves", 4, "15-20")],
        "upper": [("Push-up", "chest", 4, "AMRAP"), ("Pull-up", "back", 4, "AMRAP"), ("Pike push-up", "shoulders", 3, "8-12"), ("Inverted row", "back", 3, "8-12"), ("Chin-up", "biceps", 3, "AMRAP")],
        "lower": [("Squat", "quads", 4, "15-20"), ("Bulgarian split squat", "quads/glutes", 3, "8 each"), ("Single-leg RDL", "hamstrings", 3, "8 each"), ("Glute bridge", "glutes", 3, "12-15"), ("Calf raise", "calves", 4, "15-20")],
        "full": [("Squat", "legs", 4, "15"), ("Push-up", "chest", 4, "AMRAP"), ("Pull-up or inverted row", "back", 3, "AMRAP"), ("Reverse lunge", "legs", 3, "8 each"), ("Plank", "core", 3, "45s")],
    },
}

# Split patterns by frequency (which training slot gets which focus)
SPLITS = {
    1: ["full"],
    2: ["upper", "lower"],
    3: ["push", "pull", "legs"],
    4: ["upper", "lower", "upper", "lower"],
    5: ["push", "pull", "legs", "upper", "lower"],
    6: ["push", "pull", "legs", "push", "pull", "legs"],
    7: ["push", "pull", "legs", "upper", "lower", "full", "full"],
}


def equipment_key(gym_access):
    if not gym_access:
        return "full_gym"
    if "Bodyweight" in gym_access:
        return "bodyweight"
    if "Minimal" in gym_access or "Home" in gym_access:
        return "minimal"
    return "full_gym"


def intensity_for(style, role):
    """Return the intensity prescription suffix for a given training style and role."""
    if style == "RPE":
        return "RPE 7-8" if role in ("push", "pull", "legs", "upper", "lower", "full") else "RPE 7"
    if style == "RIR":
        return "2 RIR"
    if style == "Competition Peaking":
        return "75% 1RM"
    return "RPE 7-8"


def build_workouts(profile):
    freq = int(profile.get("trainingFrequency") or 0)
    training_days = profile.get("trainingDays") or []
    style = profile.get("trainingStyle") or "RPE"
    eq = equipment_key(profile.get("gymAccess"))

    # Cap split pattern length to actual training days chosen
    pattern = SPLITS.get(min(freq, 7), SPLITS[3])
    pattern = pattern[:len(training_days)] or pattern

    workouts = {}
    for i, day in enumerate(training_days):
        role = pattern[i % len(pattern)]
        exercises_raw = EX_LIB.get(eq, EX_LIB["full_gym"]).get(role, EX_LIB["full_gym"]["full"])
        exercises = []
        for j, (name, target, sets, reps) in enumerate(exercises_raw):
            exercises.append({
                "id": f"{day}-{j}",
                "name": name,
                "target": target,
                "sets": sets,
                "reps": reps,
                "intensity": intensity_for(style, role),
            })
        workouts[day] = {
            "focus": role.capitalize(),
            "style": style,
            "exercises": exercises,
        }
    return workouts


# ==============================================================
# ROUTES
# ==============================================================

@app.route("/")
def root():
    return {"message": "MealPrep Pro API is running"}


@app.route("/meals")
def get_meals():
    return {"meals": MEALS}


@app.route("/meals/<category>")
def get_meals_by_category(category):
    return {"meals": [m for m in MEALS if m["category"] == category]}


@app.route("/exercise-library")
def exercise_library():
    """Frontend uses this to populate the 'swap exercise' dropdown."""
    eq = request.args.get("equipment", "full_gym")
    lib = EX_LIB.get(eq, EX_LIB["full_gym"])
    # Flatten to a single list with role label
    out = []
    for role, items in lib.items():
        for (name, target, sets, reps) in items:
            out.append({"name": name, "target": target, "role": role, "defaultSets": sets, "defaultReps": reps})
    return {"exercises": out}


@app.route("/generate-plan", methods=["POST"])
def generate_plan():
    p = request.get_json() or {}
    if not p.get("trainingDays"):
        return jsonify({"detail": "Select at least one training day"}), 400
    if not p.get("age") or p["age"] < 15 or p["age"] > 120:
        return jsonify({"detail": "Valid age required (15-120)"}), 400

    targets = calc_targets(p)
    meal_plan = build_meal_plan(p, targets)
    workouts = build_workouts(p)

    # Weekly average macros
    avg = {k: 0 for k in ("calories", "protein", "carbs", "fat")}
    for day in meal_plan:
        for k in avg:
            avg[k] += day["totals"][k]
    for k in avg:
        avg[k] = round(avg[k] / 7)

    return jsonify({
        "success": True,
        "profile": p,
        "targets": targets,
        "weeklyAverage": avg,
        "mealPlan": meal_plan,
        "workouts": workouts,
        "equipment": equipment_key(p.get("gymAccess")),
    })


@app.route("/recipe", methods=["POST"])
def recipe():
    """Generate cooking instructions for a specific meal. On-demand via Pollinations."""
    data = request.get_json() or {}
    meal_name = data.get("mealName")
    description = data.get("description", "")
    if not meal_name:
        return jsonify({"detail": "mealName is required"}), 400

    prompt = f"""Provide a concise recipe for: {meal_name}
Description: {description}

Output EXACTLY in this format with no preamble or reasoning:

INGREDIENTS:
- item 1
- item 2
- (6-10 ingredients total, with quantities)

INSTRUCTIONS:
1. step one (1-2 sentences)
2. step two
3. (4-7 numbered steps, each 1-2 sentences)

PREP TIME: X minutes
COOK TIME: X minutes

Start immediately with "INGREDIENTS:"."""

    # Try multiple endpoint strategies in order — Pollinations moves things around
    endpoints_to_try = [
        # Strategy 1: simple GET with prompt in URL (anonymous-friendly, always worked)
        {
            "method": "GET",
            "url": f"https://text.pollinations.ai/{requests.utils.quote(prompt)}",
            "params": {"model": "openai"},
        },
        # Strategy 2: OpenAI-compatible POST
        {
            "method": "POST",
            "url": "https://text.pollinations.ai/openai",
            "json": {
                "messages": [
                    {"role": "system", "content": "You are a concise recipe writer. Output only the recipe in the requested format — no preamble, no reasoning, no commentary."},
                    {"role": "user", "content": prompt},
                ],
                "model": "openai",
            },
        },
        # Strategy 3: unified gen.pollinations.ai endpoint (newer)
        {
            "method": "GET",
            "url": f"https://gen.pollinations.ai/text/{requests.utils.quote(prompt)}",
        },
    ]

    last_error = None
    r = None
    text = None

    for attempt in endpoints_to_try:
        try:
            if attempt["method"] == "GET":
                r = requests.get(attempt["url"], params=attempt.get("params"), timeout=45)
            else:
                r = requests.post(attempt["url"], json=attempt["json"], timeout=45)

            if r.status_code == 200:
                # Success — parse response
                try:
                    body = r.json()
                    # OpenAI-style nested response
                    text = body["choices"][0]["message"]["content"]
                except (ValueError, KeyError, IndexError, TypeError):
                    # Plain text response
                    text = r.text
                break
            else:
                last_error = f"{attempt['url'].split('/')[2]} returned {r.status_code}"
        except requests.exceptions.RequestException as e:
            last_error = f"Request failed: {e}"
            continue

    if text is None:
        return jsonify({"detail": f"Recipe API error. Last tried: {last_error}"}), 502

    try:
        text = text.strip()

        # Strip reasoning leakage
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'^\s*\{"role":"assistant".*?"content"\s*:\s*"', "", text)
        # Find the real start at "INGREDIENTS:"
        match = re.search(r"INGREDIENTS\s*:", text, re.IGNORECASE)
        if match:
            text = text[match.start():]
        return jsonify({"recipe": text.strip()})

    except Exception as e:
        return jsonify({"detail": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
