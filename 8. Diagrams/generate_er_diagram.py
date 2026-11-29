"""
Generate the MessMind ER diagram from the live database.

    pip install graphviz            (and install Graphviz: https://graphviz.org/download/)
    python "8. Diagrams/generate_er_diagram.py"

Creates MessMind_ER_Diagram_v2.png and .svg next to this file.
Solid lines   = FOREIGN KEY constraints in MySQL
Dashed lines  = logical links of the smart-feature tables (kept without
                foreign keys so existing delete rules are unchanged)
"""

import os
import subprocess
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")

LOGICAL_LINKS = [
    ("StaffAttendance", "staff_id", "Staff"),
    ("Notification", "outlet_id", "Outlet"),
    ("ChecklistTask", "outlet_id", "Outlet"),
    ("ChecklistCompletion", "outlet_id", "Outlet"),
    ("AppUser", "outlet_id", "Outlet"),
    ("AppUser", "customer_id", "Customer"),
]
GROUPS = {
    "Organisation": ["Organization", "Outlet"],
    "People": ["Customer", "Staff", "StaffAttendance"],
    "Menu and meals": ["MealType", "Menu", "MenuItem", "MenuDetails", "MealSession", "MealAttendance"],
    "Inventory and purchasing": ["Ingredient", "MenuItemIngredient", "Supplier", "Purchase", "PurchaseItem"],
    "Orders, waste and feedback": ["CustomerOrder", "OrderItem", "FoodWaste", "Feedback"],
    "Smart features": ["Notification", "ChecklistTask", "ChecklistCompletion", "SentimentKeyword",
                       "FeedbackTheme", "ThemeKeyword"],
    "Security and audit": ["AppUser", "LoginAttempt", "AuditLog"],
}
COLORS = ["#e8f3ee", "#fdf3e1", "#eaf1fb", "#f3eefb", "#fdecec", "#eef7f7", "#f1f1f1"]


def main():
    database = os.getenv("DB_NAME", "MessMind")
    conn = mysql.connector.connect(host=os.getenv("DB_HOST"), port=int(os.getenv("DB_PORT", 3306)),
                                   user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"), database=database)
    cur = conn.cursor()
    cur.execute("""SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, COLUMN_KEY FROM information_schema.COLUMNS
                   WHERE TABLE_SCHEMA = %s ORDER BY TABLE_NAME, ORDINAL_POSITION""", (database,))
    columns = {}
    for table, column, ctype, key in cur.fetchall():
        columns.setdefault(table, []).append((column, ctype, key))
    cur.execute("""SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME FROM information_schema.KEY_COLUMN_USAGE
                   WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_NAME IS NOT NULL""", (database,))
    foreign_keys = cur.fetchall()
    cur.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE'",
                (database,))
    tables = {r[0] for r in cur.fetchall()}
    conn.close()
    fk_columns = {(t, c) for t, c, _ in foreign_keys} | {(t, c) for t, c, _ in LOGICAL_LINKS}

    lines = ['digraph MessMind {', '  graph [rankdir=LR, splines=ortho, nodesep=0.5, ranksep=1.1, fontname="Helvetica",',
             '         label="MessMind ER Diagram (generated from the live database)", labelloc=t, fontsize=22];',
             '  node [shape=plaintext, fontname="Helvetica", fontsize=10];', '  edge [color="#55706a", arrowsize=0.7];']
    for i, (group, members) in enumerate(GROUPS.items()):
        lines.append(f'  subgraph cluster_{i} {{ label="{group}"; style="rounded,filled"; color="#c9d6d1"; fillcolor="{COLORS[i]}"; fontsize=13;')
        for table in members:
            if table not in tables:
                continue
            rows = "".join(
                f'<TR><TD ALIGN="LEFT">{"🔑 " if key == "PRI" else ("🔗 " if (table, col) in fk_columns else "")}'
                f'{col}</TD><TD ALIGN="LEFT"><FONT COLOR="#78847d">{ctype}</FONT></TD></TR>'
                for col, ctype, key in columns[table])
            lines.append(f'    "{table}" [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3" BGCOLOR="white">'
                         f'<TR><TD COLSPAN="2" BGCOLOR="#176b52"><FONT COLOR="white"><B>{table}</B></FONT></TD></TR>{rows}</TABLE>>];')
        lines.append('  }')
    for table, column, ref in foreign_keys:
        lines.append(f'  "{table}" -> "{ref}" [xlabel="{column}", fontsize=8];')
    for table, column, ref in LOGICAL_LINKS:
        if table in tables:
            lines.append(f'  "{table}" -> "{ref}" [style=dashed, color="#d9a441", xlabel="{column}", fontsize=8];')
    lines.append("}")

    dot_file = HERE / "MessMind_ER_Diagram_v2.dot"
    dot_file.write_text("\n".join(lines), encoding="utf-8")
    for fmt in ("png", "svg"):
        subprocess.run(["dot", f"-T{fmt}", "-Gdpi=110", str(dot_file), "-o", str(HERE / f"MessMind_ER_Diagram_v2.{fmt}")],
                       check=True)
    dot_file.unlink()
    print("Created MessMind_ER_Diagram_v2.png and MessMind_ER_Diagram_v2.svg")


if __name__ == "__main__":
    main()
