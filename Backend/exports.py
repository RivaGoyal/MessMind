"""
MessMind Export Center
======================

Every report is produced by a SQL view or stored procedure and can be
downloaded as Excel (.xlsx), CSV or PDF:

    /exports                          list of reports
    /exports/<report>.<xlsx|csv|pdf>  download (filters: start_date, end_date, outlet_id)
"""

import csv
import io
from datetime import date, datetime

from flask import Response, abort, render_template, request

from core import app, call_proc, current_user, db_cursor, safe_error
from insights import get_outlets, period_from_request, selected_outlet_id


def _proc(name, args, result_index=0):
    def run(cursor, start, end, outlet):
        return call_proc(cursor, name, args(start, end, outlet))[result_index]
    return run


def _view(sql, args):
    def run(cursor, start, end, outlet):
        cursor.execute(sql, args(start, end, outlet))
        return cursor.fetchall()
    return run


# key: (title, description, source, [(column, header), ...], uses_period, uses_outlet, admin_only)
REPORTS = {
    "daily-sales": (
        "Daily Sales by Outlet", "Orders, revenue and cancellations per outlet per day (vw_daily_outlet_sales).",
        _view("""SELECT * FROM vw_daily_outlet_sales
                 WHERE order_day BETWEEN %s AND %s AND (%s IS NULL OR outlet_id = %s)
                 ORDER BY order_day, outlet_name""",
              lambda s, e, o: (s, e, o, o)),
        [("order_day", "Date"), ("outlet_name", "Outlet"), ("orders", "Orders"), ("revenue", "Revenue"),
         ("cancelled", "Cancelled"), ("total_orders", "All orders")], True, True, False),
    "stock-status": (
        "Ingredient Stock Status", "Stock, reorder level, 30-day usage and days of cover (vw_ingredient_stock_status).",
        _view("""SELECT * FROM vw_ingredient_stock_status WHERE (%s IS NULL OR outlet_id = %s)
                 ORDER BY stock_status, outlet_name, ingredient_name""", lambda s, e, o: (o, o)),
        [("outlet_name", "Outlet"), ("ingredient_name", "Ingredient"), ("unit", "Unit"),
         ("stock_quantity", "Stock"), ("reorder_level", "Reorder level"), ("stock_status", "Status"),
         ("daily_usage", "Daily usage"), ("days_of_cover", "Days of cover")], False, True, False),
    "reorder": (
        "Reorder List", "Suggested order quantities with supplier and cost (sp_reorder_suggestions).",
        _proc("sp_reorder_suggestions", lambda s, e, o: (o, 3, 7)),
        [("priority", "Priority"), ("outlet_name", "Outlet"), ("ingredient_name", "Ingredient"),
         ("unit", "Unit"), ("stock_quantity", "Stock"), ("suggested_quantity", "Order quantity"),
         ("supplier", "Preferred supplier"), ("unit_price", "Unit price"), ("estimated_cost", "Estimated cost")],
        False, True, False),
    "outlet-scorecard": (
        "Outlet Performance Scorecard", "Weighted outlet ranking (sp_outlet_scorecard).",
        _proc("sp_outlet_scorecard", lambda s, e, o: (s, e)),
        [("outlet_rank", "Rank"), ("outlet_name", "Outlet"), ("overall", "Overall"), ("grade", "Grade"),
         ("revenue", "Revenue"), ("orders", "Orders"), ("aov", "Avg order"), ("cancel_rate", "Cancel %"),
         ("waste_pct", "Waste %"), ("rating", "Rating"), ("attendance_rate", "Attendance %"),
         ("strength", "Strength"), ("focus", "Focus area")], True, False, False),
    "efficiency-index": (
        "MessMind Efficiency Index", "Combined efficiency score per outlet (sp_efficiency_index).",
        _proc("sp_efficiency_index", lambda s, e, o: (s, e)),
        [("outlet_name", "Outlet"), ("efficiency_index", "Index"), ("grade", "Grade"), ("waste", "Waste"),
         ("satisfaction", "Satisfaction"), ("fulfilment", "Fulfilment"), ("inventory", "Inventory"),
         ("attendance", "Attendance"), ("forecast", "Forecast accuracy"), ("coverage", "Data coverage %")],
        True, False, False),
    "waste-scores": (
        "Waste Reduction Scores", "Waste % and score per outlet vs previous period (sp_waste_reduction_score).",
        _proc("sp_waste_reduction_score", lambda s, e, o: (s, e)),
        [("outlet_name", "Outlet"), ("prepared", "Prepared"), ("wasted", "Wasted"), ("percentage", "Waste %"),
         ("previous_percentage", "Previous %"), ("score", "Score"), ("grade", "Grade")], True, False, False),
    "supplier-reliability": (
        "Supplier Reliability", "Supplier scores and purchase history (sp_supplier_reliability).",
        _proc("sp_supplier_reliability", lambda s, e, o: ()),
        [("supplier_name", "Supplier"), ("outlet_name", "Outlet"), ("score", "Score"), ("grade", "Grade"),
         ("total", "Purchases"), ("received", "Received"), ("cancelled", "Cancelled"), ("overdue", "Overdue"),
         ("fulfilment", "Fulfilment %"), ("price_variation", "Price variation %"),
         ("recommendation", "Recommendation")], False, False, False),
    "purchase-lines": (
        "Purchase Lines", "Every purchased ingredient line (vw_purchase_lines).",
        _view("""SELECT * FROM vw_purchase_lines
                 WHERE purchase_date BETWEEN %s AND %s AND (%s IS NULL OR outlet_id = %s)
                 ORDER BY purchase_date, purchase_id""", lambda s, e, o: (s, e, o, o)),
        [("purchase_date", "Date"), ("purchase_id", "Purchase"), ("purchase_status", "Status"),
         ("outlet_name", "Outlet"), ("supplier_name", "Supplier"), ("ingredient_name", "Ingredient"),
         ("quantity", "Quantity"), ("unit", "Unit"), ("unit_price", "Unit price"), ("line_amount", "Amount")],
        True, True, False),
    "menu-popularity": (
        "Menu Popularity Ranking", "Ranked menu items with previous period (sp_menu_popularity).",
        _proc("sp_menu_popularity", lambda s, e, o: (s, e, o)),
        [("current_rank", "Rank"), ("previous_rank", "Previous rank"), ("item_name", "Item"),
         ("outlet_name", "Outlet"), ("category", "Category"), ("quantity", "Quantity"), ("revenue", "Revenue"),
         ("growth", "Growth %"), ("rating", "Rating"), ("popularity_index", "Popularity index")], True, True, False),
    "menu-matrix": (
        "Menu Decision Matrix", "Menu engineering classification (sp_menu_decision_matrix).",
        _proc("sp_menu_decision_matrix", lambda s, e, o: (s, e, o)),
        [("outlet_name", "Outlet"), ("item_name", "Item"), ("class", "Class"), ("quantity", "Quantity"),
         ("price", "Price"), ("food_cost", "Food cost"), ("margin", "Margin"), ("waste", "Waste %"),
         ("action", "Decision")], True, True, False),
    "staff-attendance": (
        "Staff Attendance Performance", "Attendance rate, absence and flags per staff member (sp_attendance_insights).",
        _proc("sp_attendance_insights", lambda s, e, o: (s, e, o), result_index=4),
        [("staff_name", "Staff"), ("designation", "Designation"), ("outlet_name", "Outlet"), ("marked", "Records"),
         ("present", "Present"), ("late", "Late"), ("absent", "Absent"), ("rate", "Attendance %"),
         ("avg_hours", "Avg hours"), ("performance", "Performance"), ("flags", "Flags")], True, True, False),
    "customer-visits": (
        "Customer Visit Summary", "Orders, visit days and spend per customer (vw_customer_visit_summary).",
        _view("""SELECT * FROM vw_customer_visit_summary WHERE (%s IS NULL OR outlet_id = %s)
                 ORDER BY spend DESC""", lambda s, e, o: (o, o)),
        [("customer_name", "Customer"), ("customer_type", "Type"), ("outlet_name", "Outlet"), ("orders", "Orders"),
         ("visit_days", "Visit days"), ("spend", "Spend"), ("first_order_day", "First order"),
         ("last_order_day", "Last order")], False, True, False),
    "feedback-sentiment": (
        "Feedback with Sentiment", "Every review with its computed sentiment (vw_feedback_analysis).",
        _view("""SELECT * FROM vw_feedback_analysis
                 WHERE DATE(feedback_date) BETWEEN %s AND %s AND (%s IS NULL OR outlet_id = %s)
                 ORDER BY feedback_date DESC""", lambda s, e, o: (s, e, o, o)),
        [("feedback_date", "Date"), ("outlet_name", "Outlet"), ("customer_name", "Customer"),
         ("item_name", "Item"), ("rating", "Rating"), ("sentiment_label", "Sentiment"), ("comments", "Comment")],
        True, True, False),
    "unusual-activity": (
        "Unusual Activity", "Events detected in the last 14 days (sp_detect_anomalies).",
        _proc("sp_detect_anomalies", lambda s, e, o: (14, 2.5)),
        [("severity", "Severity"), ("event_date", "Date"), ("event_type", "Type"), ("outlet_name", "Outlet"),
         ("title", "What happened"), ("detail", "Details")], False, False, False),
    "audit-log": (
        "Audit Log", "Every recorded data change (vw_audit_log). Administrators only.",
        _view("""SELECT audit_id, changed_at, changed_by, action, table_name, record_id
                 FROM vw_audit_log WHERE DATE(changed_at) BETWEEN %s AND %s
                 ORDER BY audit_id DESC""", lambda s, e, o: (s, e)),
        [("audit_id", "Audit ID"), ("changed_at", "Changed at"), ("changed_by", "Changed by"),
         ("action", "Action"), ("table_name", "Table"), ("record_id", "Record")], True, False, True),
}


def _cell(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, str):
        return value.replace("|", ", ")
    return "" if value is None else value


@app.route("/exports")
def export_center():
    try:
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
        start, end = period_from_request()
        is_admin = (current_user() or {}).get("role") == "ADMIN"
        reports = [(key, r) for key, r in REPORTS.items() if is_admin or not r[6]]
        return render_template("export_center.html", reports=reports, outlets=outlets,
                               start_date=start.isoformat(), end_date=end.isoformat(),
                               today=date.today().isoformat())
    except Exception as error:
        return safe_error("Unable to load the Export Center", error)


@app.route("/exports/<report>.<fmt>")
def export_report(report, fmt):
    if report not in REPORTS or fmt not in ("csv", "xlsx", "pdf"):
        abort(404)
    title, description, source, columns, uses_period, uses_outlet, admin_only = REPORTS[report]
    if admin_only and (current_user() or {}).get("role") != "ADMIN":
        abort(403)

    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets) if uses_outlet else None
            rows = source(cursor, start, end, outlet_id)
        outlet_name = next((o["outlet_name"] for o in outlets if o["outlet_id"] == outlet_id), "All outlets")
        subtitle = " · ".join(filter(None, [
            f"{start.isoformat()} to {end.isoformat()}" if uses_period else None,
            outlet_name if uses_outlet else None,
            f"Generated {datetime.now():%Y-%m-%d %H:%M} by {current_user()['username']}",
        ]))
        table = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
        headers = [h for _, h in columns]
        filename = f"messmind-{report}-{date.today().isoformat()}.{fmt}"

        if fmt == "csv":
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(headers)
            writer.writerows(table)
            data, mime = ("﻿" + buffer.getvalue()).encode("utf-8"), "text/csv"
        elif fmt == "xlsx":
            data, mime = _xlsx(title, subtitle, headers, table), \
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            data, mime = _pdf(title, subtitle, headers, table), "application/pdf"

        return Response(data, mimetype=mime,
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    except Exception as error:
        return safe_error("Unable to export the report", error)


def _xlsx(title, subtitle, headers, table):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=14, color="172B27")
    ws["A2"] = subtitle
    ws["A2"].font = Font(italic=True, color="78847D")
    ws.append([])
    ws.append(headers)
    header_row = ws.max_row
    for cell in ws[header_row]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="176B52")
        cell.alignment = Alignment(vertical="center")
    for row in table:
        ws.append(row)
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(headers))}{ws.max_row}"
    for i, header in enumerate(headers, start=1):
        width = max([len(str(header))] + [len(str(r[i - 1])) for r in table[:500]]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(width, 60)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _pdf(title, subtitle, headers, table):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    cell_style = styles["BodyText"].clone("cell", fontSize=7.5, leading=9)
    head_style = cell_style.clone("head", textColor=colors.white, fontName="Helvetica-Bold")

    def p(value, style):
        text = str(value).replace("&", "&amp;").replace("<", "&lt;").replace("₹", "Rs ")
        return Paragraph(text, style)

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=title)
    data = [[p(h, head_style) for h in headers]] + [[p(c, cell_style) for c in row] for row in table]
    if not table:
        data.append([p("No data for the selected filters.", cell_style)] + [""] * (len(headers) - 1))
    grid = Table(data, repeatRows=1)
    grid.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#176B52")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6F4")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D5DDD9")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#78847D"))
        canvas.drawString(12 * mm, 7 * mm, "MessMind - Smart Food Service Management")
        canvas.drawRightString(landscape(A4)[0] - 12 * mm, 7 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build([Paragraph(title, styles["Title"]), Paragraph(subtitle, styles["Italic"]),
               Spacer(1, 6 * mm), grid], onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
