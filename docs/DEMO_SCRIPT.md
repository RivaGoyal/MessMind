# MessMind – 3-Minute Demo Video Script

**Set-up:** run `python setup_database.py --reset --demo` the day before, so the data ends "today". Record the screen at 1920×1080 with OBS Studio or Xbox Game Bar (Win + Alt + R). Close other tabs and turn off notifications.

**Story:** *one morning in the life of an outlet manager.*

| Time | Screen | What you say |
|---|---|---|
| 0:00–0:15 | Login page → sign in | "This is MessMind, a database-driven management system for hostel messes, hotels, restaurants and cafes. Every business rule and analytic runs inside MySQL." |
| 0:15–0:35 | Dashboard → bell icon → Notification Center | "The day starts with the operational briefing. MySQL raised these alerts by itself: a scheduled event runs every ten minutes, so low stock and a 1-star review are already waiting for me." |
| 0:35–0:55 | Daily Checklist | "My checklist combines standard tasks with tasks generated from live data, such as which ingredients to reorder and which sessions still need waste recorded. I tick tasks off as I go." |
| 0:55–1:20 | Demand Predictor → scroll to the model comparison | "How many meals should we cook tomorrow? MessMind forecasts each meal with a weighted moving average adjusted for the weekday. Here it compares three models on real history, and the weekday model is the most accurate, so that's the one we use." |
| 1:20–1:40 | Preparation Planner | "That forecast becomes a cooking plan: plates per item and the ingredients needed. Anything we're short of is flagged before service." |
| 1:40–1:55 | Reorder Suggestions → Excel export | "Reorder quantities come from actual consumption and supplier lead time. One click exports the order list to Excel." |
| 1:55–2:15 | Orders → create an order that exceeds stock | "Integrity is enforced in the database. If I order more than we have in stock, a trigger refuses it with a clear message, so stock can never go negative." |
| 2:15–2:30 | Audit Log | "Every change is recorded by audit triggers: who changed what, with the old and new values." |
| 2:30–2:45 | QR Feedback → scan with a phone → submit a rating | "Customers scan this code and rate their meal. The stored procedure validates and rate-limits it, and the feedback goes straight into sentiment analysis." |
| 2:45–3:00 | Efficiency Index | "Finally, the Efficiency Index combines waste, satisfaction, fulfilment, inventory, attendance and forecast accuracy into one score per outlet, so management knows exactly where to improve. That's MessMind." |

**Tips**
- Rehearse once with a timer. Cut pauses in editing (Clipchamp on Windows is free).
- Zoom the browser to 110% so tables are readable in the video.
- End on the Efficiency Index or on the terminal showing `101 passed`.
