"""
MessMind Smart Insights (web layer)
===================================

All calculations are done in MySQL by the stored procedures in
"3. Procedures/02_analytics_procedures.sql". The functions below only:

  1. read and validate the filters from the URL,
  2. CALL the matching stored procedure,
  3. arrange the result sets for the page (chart data, labels, wording).

| Page                            | Stored procedure               |
|---------------------------------|--------------------------------|
| Meal Demand Predictor           | sp_demand_forecast, sp_forecast_model_comparison |
| Meal Preparation Planner        | sp_preparation_plan            |
| Smart Reorder Suggestions       | sp_reorder_suggestions         |
| Ingredient Consumption Insights | sp_ingredient_consumption      |
| Waste Reduction Score           | sp_waste_reduction_score       |
| Outlet Performance Scorecard    | sp_outlet_scorecard            |
| Purchase Spending Analytics     | sp_purchase_analytics          |
| Supplier Reliability Score      | sp_supplier_reliability        |
| Peak Hour Analyzer              | sp_peak_hours                  |
| Meal Session Utilization        | sp_session_utilization         |
| Customer Return Rate            | sp_customer_return_rate        |
| Customer Feedback Intelligence  | sp_feedback_intelligence       |
| Staff Attendance Insights       | sp_attendance_insights         |
| Menu Popularity Ranking         | sp_menu_popularity             |
| Menu Decision Matrix            | sp_menu_decision_matrix        |
| Unusual Activity Detector       | sp_detect_anomalies            |
"""

import statistics
from collections import defaultdict
from datetime import date, timedelta

from flask import render_template, request

from core import app, call_proc, db_cursor, safe_error

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ==========================================
# SHARED HELPERS
# ==========================================

def grade_for(score):
    if score is None:
        return "N/A"
    if score >= 85:
        return "A"
    if score >= 70:
        return "B"
    if score >= 55:
        return "C"
    if score >= 40:
        return "D"
    return "E"


def grade_color(grade):
    return {"A": "success", "B": "primary", "C": "warning", "D": "danger", "E": "danger"}.get(grade, "secondary")


def get_outlets(cursor):
    cursor.execute("SELECT outlet_id, outlet_name, city FROM Outlet ORDER BY outlet_name")
    return cursor.fetchall()


def selected_outlet_id(outlets):
    """Validated outlet_id from the query string, or None for all outlets."""
    value = (request.args.get("outlet_id") or "").strip()
    if not value.isdigit():
        return None
    value = int(value)
    return value if any(o["outlet_id"] == value for o in outlets) else None


def period_from_request(default_days=30):
    """start_date / end_date from the URL. No future dates; start is never after end."""
    today = date.today()

    def parse(name, fallback):
        try:
            return date.fromisoformat(request.args.get(name, "") or "")
        except ValueError:
            return fallback

    start = min(parse("start_date", today - timedelta(days=default_days - 1)), today)
    end = min(parse("end_date", today), today)
    if start > end:
        start, end = end, start
    return start, end


def target_date_from_request(default_offset=1, max_days=14):
    today = date.today()
    try:
        target = date.fromisoformat(request.args.get("target_date", "") or "")
    except ValueError:
        target = today + timedelta(days=default_offset)
    return min(max(target, today), today + timedelta(days=max_days))


def int_arg(name, default, low, high):
    value = request.args.get(name, type=int)
    return value if value is not None and low <= value <= high else default


def render_insight(template, **context):
    return render_template(template, today=date.today().isoformat(), **context)


def split_list(value):
    return [v for v in (value or "").split("|") if v]


# ==========================================
# 1. MEAL DEMAND PREDICTOR
# ==========================================

def meal_demand_predictor():
    try:
        target = target_date_from_request()
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            forecast_rows, trend_rows = call_proc(cursor, "sp_demand_forecast", (target, outlet_id))
            comparison = call_proc(cursor, "sp_forecast_model_comparison", (outlet_id,))[-1]

        trends = defaultdict(list)
        for t in trend_rows:
            trends[(t["outlet_id"], t["meal_type_id"])].append(
                {"date": t["service_date"].isoformat(), "meals": int(t["meals"] or 0)})

        predictions = []
        for r in forecast_rows:
            predictions.append({
                "outlet_name": r["outlet_name"],
                "meal_name": r["meal_name"],
                "meals": {"prediction": r["meals_pred"], "low": r["meals_low"], "high": r["meals_high"],
                          "confidence": r["confidence"], "samples": r["samples"],
                          "weekday_factor": r["weekday_factor"]},
                "orders": {"prediction": r["orders_pred"]} if r["orders_pred"] is not None else None,
                "attendance": {"prediction": r["attendance_pred"]} if r["attendance_pred"] is not None else None,
                "accuracy": r["accuracy"],
                "last_actual": int(r["last_actual"] or 0),
                "last_date": r["last_date"],
                "trend": trends[(r["outlet_id"], r["meal_type_id"])],
                "scheduled_session": r["scheduled_session_id"],
            })

        accuracies = [p["accuracy"] for p in predictions if p["accuracy"] is not None]
        best = None
        if comparison:
            averages = {
                "Simple 7-session average": statistics.mean(c["simple_average"] for c in comparison),
                "Weighted moving average": statistics.mean(c["weighted_average"] for c in comparison),
                "Weighted average x weekday factor": statistics.mean(c["weighted_weekday"] for c in comparison),
            }
            best = {"averages": {k: round(v, 1) for k, v in averages.items()},
                    "winner": max(averages, key=averages.get)}

        return render_insight(
            "demand_predictor.html",
            predictions=predictions,
            comparison=comparison,
            best_model=best,
            outlets=outlets,
            selected_outlet=outlet_id,
            target_date=target.isoformat(),
            target_weekday=WEEKDAYS[target.weekday()],
            max_date=(date.today() + timedelta(days=14)).isoformat(),
            summary={
                "total_meals": round(sum(p["meals"]["prediction"] or 0 for p in predictions)),
                "groups": len(predictions),
                "scheduled": sum(1 for p in predictions if p["scheduled_session"]),
                "accuracy": round(statistics.mean(accuracies), 1) if accuracies else None,
            },
        )
    except Exception as error:
        return safe_error("Unable to load the Meal Demand Predictor", error)


# ==========================================
# 2. MEAL PREPARATION PLANNER
# ==========================================

def meal_preparation_planner():
    try:
        target = target_date_from_request(default_offset=0, max_days=7)
        buffer_pct = int_arg("buffer", 5, 0, 30)

        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            sessions, items, ingredients = call_proc(
                cursor, "sp_preparation_plan", (target, outlet_id, buffer_pct))

        by_session = defaultdict(list)
        for item in items:
            item["available"] = bool(item["is_available"])
            by_session[item["session_id"]].append(item)

        plans = []
        for s in sessions:
            rows = by_session.get(s["session_id"], [])
            plans.append({
                "session": s,
                "predicted_meals": round(s["predicted_meals"] or 0),
                "confidence": s["confidence"],
                "item_rows": rows,
                "total_recommended": sum(int(r["recommended"] or 0) for r in rows),
            })

        return render_insight(
            "preparation_planner.html",
            plans=plans,
            ingredients=ingredients,
            outlets=outlets,
            selected_outlet=outlet_id,
            target_date=target.isoformat(),
            max_date=(date.today() + timedelta(days=7)).isoformat(),
            buffer=buffer_pct,
            shortfalls=sum(1 for n in ingredients if n["status"] == "SHORTFALL"),
        )
    except Exception as error:
        return safe_error("Unable to load the Meal Preparation Planner", error)


# ==========================================
# 3. SMART REORDER SUGGESTIONS
# ==========================================

def smart_reorder_suggestions():
    try:
        lead = int_arg("lead_days", 3, 1, 30)
        cover = int_arg("cover_days", 7, 1, 60)
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            plan = call_proc(cursor, "sp_reorder_suggestions", (outlet_id, lead, cover))[0]

        to_order = [p for p in plan if (p["suggested_quantity"] or 0) > 0]
        return render_insight(
            "reorder_suggestions.html",
            plan=plan,
            outlets=outlets,
            selected_outlet=outlet_id,
            lead_days=lead,
            cover_days=cover,
            summary={
                "critical": sum(1 for p in plan if p["priority"] == "CRITICAL"),
                "high": sum(1 for p in plan if p["priority"] == "HIGH"),
                "plan": sum(1 for p in plan if p["priority"] == "PLAN"),
                "to_order": len(to_order),
                "cost": round(sum(p["estimated_cost"] or 0 for p in to_order), 2),
                "unpriced": sum(1 for p in to_order if p["estimated_cost"] is None),
            },
        )
    except Exception as error:
        return safe_error("Unable to load Smart Reorder Suggestions", error)


# ==========================================
# 4. INGREDIENT CONSUMPTION INSIGHTS
# ==========================================

def ingredient_consumption_insights():
    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            rows, daily = call_proc(cursor, "sp_ingredient_consumption", (start, end, outlet_id))

        for r in rows:
            r["change"] = r["change_pct"]

        labels = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
        usage = defaultdict(dict)
        for d in daily:
            usage[d["ingredient_id"]][d["order_day"].isoformat()] = d["consumed"]
        names = {r["ingredient_id"]: f'{r["ingredient_name"]} ({r["unit"]}) - {r["outlet_name"]}' for r in rows}
        chart_series = [{"label": names.get(iid, str(iid)), "data": [values.get(day, 0) for day in labels]}
                        for iid, values in usage.items()]

        return render_insight(
            "ingredient_consumption.html",
            rows=rows,
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            chart_labels=labels,
            chart_series=chart_series,
            summary={
                "tracked": len(rows),
                "used": sum(1 for r in rows if r["consumed"] > 0),
                "rising": sum(1 for r in rows if r["change"] is not None and r["change"] >= 20),
                "falling": sum(1 for r in rows if r["change"] is not None and r["change"] <= -20),
                "spend": round(sum(r["spend"] for r in rows), 2),
            },
        )
    except Exception as error:
        return safe_error("Unable to load Ingredient Consumption Insights", error)


# ==========================================
# 5. WASTE REDUCTION SCORE
# ==========================================

def waste_reduction_score():
    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            scores, contributors, weekly = call_proc(cursor, "sp_waste_reduction_score", (start, end))

        top = defaultdict(list)
        for c in contributors:
            top[c["outlet_id"]].append(c)

        rows = []
        for s in scores:
            data = None
            tips = []
            if s["score"] is not None:
                data = {k: s[k] for k in ("prepared", "wasted", "percentage", "previous_percentage",
                                          "score", "efficiency", "trend", "grade")}
                data["change"] = s["change_pts"]
                if data["percentage"] >= 20:
                    tips.append("Waste is above 20%. Reduce preparation for the top contributors.")
                if data["change"] is not None and data["change"] > 2:
                    tips.append("Waste increased versus the previous period. Review recent preparation quantities.")
                if data["change"] is not None and data["change"] < -2:
                    tips.append("Good progress. Keep the current preparation approach.")
                if not tips:
                    tips.append("Waste is under control. Continue monitoring each session.")
            rows.append({"outlet_id": s["outlet_id"], "outlet_name": s["outlet_name"], "data": data,
                         "contributors": top.get(s["outlet_id"], []), "tips": tips})

        weeks = sorted({w["week_start"].isoformat() for w in weekly})
        series = defaultdict(dict)
        for w in weekly:
            series[w["outlet_name"]][w["week_start"].isoformat()] = w["percentage"]
        chart_series = [{"label": name, "data": [values.get(week) for week in weeks]}
                        for name, values in series.items()]

        scored = [r["data"]["score"] for r in rows if r["data"]]
        return render_insight(
            "waste_score.html",
            rows=rows,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            weeks=weeks,
            chart_series=chart_series,
            overall=round(statistics.mean(scored), 1) if scored else None,
            grade_for=grade_for,
            grade_color=grade_color,
        )
    except Exception as error:
        return safe_error("Unable to load the Waste Reduction Score", error)


# ==========================================
# 6. OUTLET PERFORMANCE SCORECARD
# ==========================================

SCORECARD_WEIGHTS = [
    ("revenue_score", "Revenue", 20),
    ("orders_score", "Order volume", 15),
    ("fulfilment", "Order fulfilment", 15),
    ("waste_score", "Waste reduction", 20),
    ("inventory_health", "Inventory health", 10),
    ("satisfaction", "Customer satisfaction", 15),
    ("attendance_rate", "Staff attendance", 5),
]


def outlet_performance_scorecard():
    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            metrics = call_proc(cursor, "sp_outlet_scorecard", (start, end))[0]

        for m in metrics:
            m["rank"] = m["outlet_rank"]
            m["waste"] = {"percentage": m["waste_pct"]} if m["waste_pct"] is not None else None
            m["components"] = [{"label": label, "value": m[key], "weight": weight}
                               for key, label, weight in SCORECARD_WEIGHTS]

        return render_insight(
            "outlet_scorecard.html",
            metrics=metrics,
            weights=SCORECARD_WEIGHTS,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            grade_color=grade_color,
        )
    except Exception as error:
        return safe_error("Unable to load the Outlet Performance Scorecard", error)


# ==========================================
# 7. PURCHASE SPENDING ANALYTICS
# ==========================================

def purchase_spending_analytics():
    try:
        start, end = period_from_request(default_days=90)
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            (summary_rows, status_rows, by_supplier, by_outlet,
             ingredient_rows, trend_rows) = call_proc(cursor, "sp_purchase_analytics", (start, end, outlet_id))

        summary = summary_rows[0]
        summary["change"] = summary["change_pct"]
        summary["average"] = summary["average"] or 0

        insights = []
        if summary["previous"] > 0 and summary["change"] is not None:
            direction = "higher" if summary["change"] >= 0 else "lower"
            insights.append(f'Spending is {abs(summary["change"]):.1f}% {direction} than the previous period.')
        if by_supplier and by_supplier[0]["share"] >= 50 and len(by_supplier) > 1:
            insights.append(f'{by_supplier[0]["name"]} receives {by_supplier[0]["share"]}% of spending. '
                            "Consider comparing quotes from other suppliers.")
        for row in ingredient_rows:
            if row["price_change"] is not None and row["price_change"] >= 10:
                insights.append(f'{row["ingredient_name"]} ({row["outlet_name"]}) price rose '
                                f'{row["price_change"]}% during the period.')
        pending = next((s for s in status_rows if s["status"] == "PENDING"), None)
        if pending:
            insights.append(f'{pending["count"]} purchase(s) worth ₹{pending["amount"]:.2f} are still pending.')
        if not insights:
            insights.append("Purchasing is steady with no unusual changes in this period.")

        return render_insight(
            "purchase_analytics.html",
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            summary=summary,
            status_breakdown=status_rows,
            by_supplier=by_supplier,
            by_outlet=by_outlet,
            ingredient_rows=ingredient_rows,
            trend_labels=[t["period"] for t in trend_rows],
            trend_values=[t["amount"] for t in trend_rows],
            trend_unit=summary["trend_unit"],
            insights=insights[:6],
        )
    except Exception as error:
        return safe_error("Unable to load Purchase Spending Analytics", error)


# ==========================================
# 8. SUPPLIER RELIABILITY SCORE
# ==========================================

def supplier_reliability_score():
    try:
        with db_cursor() as (_, cursor):
            suppliers = call_proc(cursor, "sp_supplier_reliability")[0]
        scored = [s for s in suppliers if s["score"] is not None]
        return render_insight(
            "supplier_reliability.html",
            suppliers=suppliers,
            grade_color=grade_color,
            summary={
                "suppliers": len(suppliers),
                "average": round(statistics.mean(s["score"] for s in scored), 1) if scored else None,
                "reliable": sum(1 for s in scored if s["score"] >= 70),
                "at_risk": sum(1 for s in scored if s["score"] < 55),
                "overdue": sum(int(s["overdue"] or 0) for s in suppliers),
            },
        )
    except Exception as error:
        return safe_error("Unable to load the Supplier Reliability Score", error)


# ==========================================
# 9. PEAK HOUR ANALYZER
# ==========================================

def peak_hour_analyzer():
    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            hours, heat_rows, outlet_peaks, meal_rows = call_proc(cursor, "sp_peak_hours", (start, end, outlet_id))

        for h in hours:
            h["label"] = f'{h["hour"]:02d}:00 - {h["hour"]:02d}:59'
        heatmap = defaultdict(dict)
        weekday_totals = defaultdict(int)
        for r in heat_rows:
            heatmap[r["weekday"]][r["hour"]] = r["orders"]
            weekday_totals[r["weekday"]] += r["orders"]
        for p in outlet_peaks:
            p["hour"] = f'{p["hour"]:02d}:00'

        peak = max(hours, key=lambda x: x["orders"]) if hours else None
        quiet = min(hours, key=lambda x: x["orders"]) if hours else None
        busiest = max(weekday_totals, key=weekday_totals.get) if weekday_totals else None

        recommendations = [f'{h["label"]}: about {h["per_day"]} orders per day. '
                           "Schedule extra serving staff and pre-prepare popular items."
                           for h in hours if h["level"] == "PEAK"]
        if quiet and peak and quiet["hour"] != peak["hour"]:
            recommendations.append(f'{quiet["label"]} is the quietest active hour. Use it for cleaning, '
                                   "stock checks and preparation for the next session.")

        return render_insight(
            "peak_hours.html",
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            hours=hours,
            peak=peak,
            quiet=quiet,
            busiest_day=WEEKDAYS[busiest] if busiest is not None else None,
            total_orders=sum(h["orders"] for h in hours),
            weekdays=WEEKDAYS,
            heatmap=heatmap,
            heat_max=max((r["orders"] for r in heat_rows), default=0),
            active_hours=[h["hour"] for h in hours],
            outlet_peaks=outlet_peaks,
            meal_peaks=[(m["meal_name"], m["hour"], m["orders"]) for m in meal_rows],
            recommendations=recommendations,
        )
    except Exception as error:
        return safe_error("Unable to load the Peak Hour Analyzer", error)


# ==========================================
# 10. MEAL SESSION UTILIZATION
# ==========================================

def meal_session_utilization():
    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            summary_rows, sessions = call_proc(cursor, "sp_session_utilization", (start, end, outlet_id))

        for r in summary_rows:
            if r["empty_sessions"]:
                r["advice"] += f' {int(r["empty_sessions"])} session(s) had no orders or attendance.'
        scored = [r["utilization"] for r in summary_rows if r["utilization"] is not None]

        return render_insight(
            "session_utilization.html",
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            sessions=sessions,
            summary_rows=summary_rows,
            overall=round(statistics.mean(scored), 1) if scored else None,
            total_sessions=sum(int(r["sessions"]) for r in summary_rows),
            empty_sessions=sum(int(r["empty_sessions"] or 0) for r in summary_rows),
        )
    except Exception as error:
        return safe_error("Unable to load Meal Session Utilization", error)


# ==========================================
# 11. CUSTOMER RETURN RATE
# ==========================================

def customer_return_rate():
    try:
        start, end = period_from_request(default_days=90)
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            summary_rows, by_outlet, by_type, loyal, lapsed, weekly = call_proc(
                cursor, "sp_customer_return_rate", (start, end, outlet_id))

        s = summary_rows[0]
        summary = {"active": s["active"] or 0, "returning": int(s["returning_customers"] or 0),
                   "rate": s["rate"] or 0, "new": int(s["new_customers"] or 0),
                   "avg_orders": s["avg_orders"] or 0, "avg_gap": s["avg_gap"], "walk_in": s["walk_in"] or 0}
        for group in by_outlet + by_type:
            group["returning"] = int(group["returning_customers"] or 0)
        for c in lapsed:
            c["last"] = c["last_ever"]

        return render_insight(
            "customer_return_rate.html",
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            summary=summary,
            by_outlet=by_outlet,
            by_type=by_type,
            loyal=loyal,
            lapsed=lapsed,
            weeks=[w["week_start"].isoformat() for w in weekly],
            weekly_new=[w["new_customers"] for w in weekly],
            weekly_returning=[w["returning_customers"] for w in weekly],
        )
    except Exception as error:
        return safe_error("Unable to load the Customer Return Rate", error)


# ==========================================
# 12. CUSTOMER FEEDBACK INTELLIGENCE
# ==========================================

def feedback_intelligence():
    try:
        start, end = period_from_request(default_days=90)
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            (summary_rows, sentiment_rows, themes, item_rows,
             weekly, attention) = call_proc(cursor, "sp_feedback_intelligence", (start, end, outlet_id))

        s = summary_rows[0]
        summary = {"total": s["total"] or 0, "avg_rating": s["avg_rating"], "positive": s["positive"] or 0,
                   "negative": s["negative"] or 0, "with_comments": int(s["with_comments"] or 0)}
        sentiment_counts = {"Positive": 0, "Neutral": 0, "Negative": 0}
        for r in sentiment_rows:
            sentiment_counts[r["sentiment_label"]] = r["count"]
        for a in attention:
            a["themes"] = split_list(a["themes"])

        insights = [f'{t["theme"]}: {int(t["negative"])} negative mention(s). {t["action"]}'
                    for t in themes[:3] if t["negative"]]
        insights += [f'{i["item_name"]} ({i["outlet_name"]}) averages {i["avg_rating"]} stars. '
                     "Review recipe, portion and presentation."
                     for i in item_rows if i["status"] == "Needs attention"]
        favourites = [i for i in item_rows if i["status"] == "Customer favourite"]
        if favourites:
            best = max(favourites, key=lambda i: (i["avg_rating"], i["reviews"]))
            insights.append(f'{best["item_name"]} is a customer favourite. Feature it prominently on the menu.')
        if not insights:
            insights.append("No recurring complaints detected in this period.")

        return render_insight(
            "feedback_intelligence.html",
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            summary=summary,
            sentiment_counts=sentiment_counts,
            themes=themes,
            item_rows=item_rows,
            insights=insights[:8],
            attention=attention,
            weeks=[w["week_start"].isoformat() for w in weekly],
            weekly_rating=[w["avg_rating"] for w in weekly],
        )
    except Exception as error:
        return safe_error("Unable to load Customer Feedback Intelligence", error)


# ==========================================
# 13. STAFF ATTENDANCE INSIGHTS
# ==========================================

def staff_attendance_insights():
    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            summary_rows, status_rows, daily, weekday_rows, staff_rows = call_proc(
                cursor, "sp_attendance_insights", (start, end, outlet_id))

        for s in staff_rows:
            s["flags"] = split_list(s["flags"])
            s["leave"] = s["on_leave"]
        for w in weekday_rows:
            w["day"] = WEEKDAYS[w["weekday"]]
        worst = max(weekday_rows, key=lambda w: w["rate"]) if weekday_rows else None

        summary = summary_rows[0]
        summary["late"] = int(summary["late"] or 0)
        summary["rate"] = summary["rate"] or 0
        summary["absenteeism"] = summary["absenteeism"] or 0
        summary["flagged"] = sum(1 for s in staff_rows if s["flags"])

        return render_insight(
            "attendance_insights.html",
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            summary=summary,
            status_counts={r["status"]: r["count"] for r in status_rows},
            staff_rows=staff_rows,
            days=[d["day"].isoformat() for d in daily],
            daily_rate=[d["rate"] for d in daily],
            weekday_rows=weekday_rows,
            worst_day={"day": worst["day"], "rate": worst["rate"]} if worst else None,
        )
    except Exception as error:
        return safe_error("Unable to load Staff Attendance Insights", error)


# ==========================================
# 14. MENU POPULARITY RANKING
# ==========================================

def menu_popularity_ranking():
    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            rows, category_rows = call_proc(cursor, "sp_menu_popularity", (start, end, outlet_id))

        for r in rows:
            r["rank"] = r["current_rank"]
            r["index"] = r["popularity_index"]
            r["quantity"] = int(r["quantity"] or 0)
            r["previous_quantity"] = int(r["previous_quantity"] or 0)
        top = [r for r in rows if r["rank"]][:10]

        return render_insight(
            "menu_popularity.html",
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            rows=rows,
            category_rows=category_rows,
            chart_labels=[r["item_name"] if outlet_id else f'{r["item_name"]} ({r["outlet_name"]})' for r in top],
            chart_current=[r["quantity"] for r in top],
            chart_previous=[r["previous_quantity"] for r in top],
            summary={
                "items": len(rows),
                "sold_items": sum(1 for r in rows if r["rank"]),
                "not_sold": sum(1 for r in rows if r["quantity"] == 0),
                "risers": sum(1 for r in rows if (r["rank_change"] or 0) > 0),
                "fallers": sum(1 for r in rows if (r["rank_change"] or 0) < 0),
                "top": top[0] if top else None,
            },
        )
    except Exception as error:
        return safe_error("Unable to load the Menu Popularity Ranking", error)


# ==========================================
# 15. MENU DECISION MATRIX
# ==========================================

MATRIX_CLASSES = {
    "STAR": ("⭐ Star", "success", "High popularity and high profit. Keep, feature prominently and protect quality."),
    "PLOWHORSE": ("🐎 Plowhorse", "primary", "Popular but low margin. Review recipe cost or increase the price slightly."),
    "PUZZLE": ("🧩 Puzzle", "warning", "Profitable but rarely ordered. Promote, rename or reposition on the menu."),
    "DOG": ("🐕 Dog", "danger", "Low popularity and low profit. Redesign or remove from the menu."),
}


def menu_decision_matrix():
    try:
        start, end = period_from_request(default_days=60)
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            rows = call_proc(cursor, "sp_menu_decision_matrix", (start, end, outlet_id))[0]

        for r in rows:
            r["label"], r["color"], _ = MATRIX_CLASSES[r["class"]]
            r["notes"] = split_list(r["notes"])
            r["quantity"] = int(r["quantity"] or 0)

        return render_insight(
            "menu_decision_matrix.html",
            outlets=outlets,
            selected_outlet=outlet_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            rows=rows,
            quadrants={k: [r for r in rows if r["class"] == k] for k in MATRIX_CLASSES},
            classes=MATRIX_CLASSES,
            scatter=[{"x": r["quantity"], "y": r["margin"] if r["margin"] is not None else r["price"],
                      "label": r["item_name"], "class": r["class"]} for r in rows],
        )
    except Exception as error:
        return safe_error("Unable to load the Menu Decision Matrix", error)


# ==========================================
# 16. UNUSUAL ACTIVITY DETECTOR
# ==========================================

def unusual_activity_detector():
    try:
        recent = int_arg("recent_days", 14, 1, 60)
        threshold = request.args.get("threshold", type=float)
        threshold = threshold if threshold is not None and 1.5 <= threshold <= 5 else 2.5

        with db_cursor() as (_, cursor):
            anomalies = call_proc(cursor, "sp_detect_anomalies", (recent, threshold))[0]

        types = defaultdict(int)
        for a in anomalies:
            a["date"] = a["event_date"]
            a["type"] = a["event_type"]
            types[a["type"]] += 1

        return render_insight(
            "unusual_activity.html",
            anomalies=anomalies,
            types=dict(types),
            recent_days=recent,
            threshold=threshold,
            summary={
                "total": len(anomalies),
                "critical": sum(1 for a in anomalies if a["severity"] == "CRITICAL"),
                "warning": sum(1 for a in anomalies if a["severity"] == "WARNING"),
                "info": sum(1 for a in anomalies if a["severity"] == "INFO"),
            },
        )
    except Exception as error:
        return safe_error("Unable to load the Unusual Activity Detector", error)


# ==========================================
# ROUTE REGISTRATION
# ==========================================

INSIGHT_ROUTES = [
    ("/insights/demand-predictor", meal_demand_predictor),
    ("/insights/preparation-planner", meal_preparation_planner),
    ("/insights/reorder-suggestions", smart_reorder_suggestions),
    ("/insights/ingredient-consumption", ingredient_consumption_insights),
    ("/insights/waste-score", waste_reduction_score),
    ("/insights/outlet-scorecard", outlet_performance_scorecard),
    ("/insights/purchase-analytics", purchase_spending_analytics),
    ("/insights/supplier-reliability", supplier_reliability_score),
    ("/insights/peak-hours", peak_hour_analyzer),
    ("/insights/session-utilization", meal_session_utilization),
    ("/insights/customer-return-rate", customer_return_rate),
    ("/insights/feedback-intelligence", feedback_intelligence),
    ("/insights/attendance-insights", staff_attendance_insights),
    ("/insights/menu-popularity", menu_popularity_ranking),
    ("/insights/menu-decision-matrix", menu_decision_matrix),
    ("/insights/unusual-activity", unusual_activity_detector),
]

for _rule, _view in INSIGHT_ROUTES:
    app.add_url_rule(_rule, _view.__name__, _view)
