# 🚀 MealPrep Pro — Quick Start (Flask Edition)

A lightweight Flask backend + HTML/JS frontend that uses Google Gemini to generate personalized 7-day meal plans.

## 📁 Project Structure

```
mealprep-pro/
├── .gitignore
├── QUICK_START.md
├── backend/
│   ├── main.py             ← Flask app (uses Gemini)
│   ├── nutrition_db.json   ← Meals database (edit to customize!)
│   ├── requirements.txt    ← Python dependencies (just 4)
│   └── .env                ← Your Gemini API key (YOU create this)
└── frontend/
    └── index.html          ← The web app
```

## Step 1: Get a Free Gemini API Key

1. Go to https://aistudio.google.com/app/apikey
2. Click **"Create API Key"** (no credit card needed)
3. Copy the key — it starts with `AIza...`

## Step 2: Create the `.env` File

In the `backend/` folder, create a file named `.env` (no extension) containing:

```
GEMINI_API_KEY=your_actual_key_here
```

⚠️ **Never commit this file.** Your `.gitignore` already excludes it.

## Step 3: Install Dependencies

In VS Code's terminal:

```bash
cd backend
pip install -r requirements.txt
```

Takes ~15 seconds. No more Rust wheel builds — Flask uses pure Python dependencies.

## Step 4: Run the Backend

```bash
python main.py
```

You should see:
```
 * Running on http://0.0.0.0:8000
 * Debug mode: on
```

**Leave this terminal running.** Open a new one for step 5.

## Step 5: Run the Frontend

In a **new terminal**:

```bash
cd frontend
python -m http.server 5500
```

## Step 6: Use the App

1. Open http://localhost:5500 in your browser
2. Fill out the profile form
3. Click **"Generate Plan"**
4. Wait ~5-10 seconds — your personalized meal plan appears

## ✅ Test Backend Without Frontend

Curious if the backend works on its own? Open a browser to:

- http://127.0.0.1:8000/ → returns a status message
- http://127.0.0.1:8000/meals → returns all 26 meals as JSON
- http://127.0.0.1:8000/meals/breakfast → returns just breakfast meals

## ❌ Troubleshooting

**"GEMINI_API_KEY environment variable not set"**
- Make sure `.env` is inside the `backend/` folder
- Make sure it says `GEMINI_API_KEY=...` with no quotes and no spaces
- On Windows, ensure the file is literally named `.env` — not `.env.txt` (File Explorer hides `.txt` extensions by default)

**"Cannot reach Gemini API" / Connection refused**
- Your network may be blocking Google's API (common on school/work/hackathon Wi-Fi)
- Test: `curl https://generativelanguage.googleapis.com` — if it fails, switch to phone hotspot

**"Failed to fetch" in the browser**
- Make sure the backend is still running in its terminal
- Make sure the frontend and backend are on different terminals (not the same one)

**Port 8000 already in use**
- Something else is using that port. Close other Python apps, or edit the last line of `main.py` to use a different port like `port=8001` (you'd also need to update the API URL in `frontend/index.html`)

## 🎯 Why Flask Instead of FastAPI?

For a 4-endpoint prototype app, Flask is:
- Simpler: no Pydantic models, no async/await boilerplate
- Smaller: 4 dependencies instead of 6
- More forgiving: installs cleanly on any Python version

Both frameworks work fine for production. FastAPI shines when you have many endpoints, complex validation, or heavy async I/O. For this app, Flask is the right tool.

## 🔧 Customize the Meal Database

Edit `backend/nutrition_db.json` to add your own meals. Each entry needs:
```json
{
  "name": "My Custom Meal",
  "category": "lunch",
  "calories": 500,
  "protein": 40,
  "carbs": 50,
  "fat": 15,
  "description": "Short description for the AI to understand"
}
```

Restart the backend after editing (or run with `python main.py` and Flask's debug reloader picks it up automatically).
