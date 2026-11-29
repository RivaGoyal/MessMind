"""The SQL layer: functions, analytics procedures and the SQL test suite."""
from conftest import query


def call(conn, name, *args):
    cur = conn.cursor(dictionary=True)
    cur.callproc(name, args)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        results = cur.stored_results
        results = list(results() if callable(results) else results)
    rows = [r.fetchall() for r in results]
    cur.close()
    return rows


def test_scoring_functions(db):
    row = query(db, "SELECT fn_grade(90) AS g, fn_waste_score(10, 12) AS w, fn_pct(1, 4) AS p")[0]
    assert row["g"] == "A" and float(row["w"]) == 72.0 and float(row["p"]) == 25.0


def test_sentiment_handles_negation(db):
    row = query(db, "SELECT fn_text_sentiment('not good') AS neg, fn_text_sentiment('very good') AS pos")[0]
    assert float(row["neg"]) < 0 < float(row["pos"])


def test_sql_test_suite_passes(db):
    import setup_database
    cur = db.cursor()
    setup_database.run_script(cur, setup_database.TESTS_SCRIPT, query(db, "SELECT DATABASE() AS d")[0]["d"])
    cur.close()
    result = call(db, "sp_run_messmind_tests")
    assert "ALL SQL TESTS PASSED" in str(result[-1])


def test_forecast_model_comparison_returns_three_models(db):
    rows = call(db, "sp_forecast_model_comparison", None)[-1]
    assert rows
    for r in rows:
        for key in ("simple_average", "weighted_average", "weighted_weekday"):
            assert 0 <= float(r[key]) <= 100


def test_every_insight_procedure_runs(db):
    from datetime import date, timedelta
    end, start = date.today(), date.today() - timedelta(days=20)
    for name, args in [("sp_demand_forecast", (end + timedelta(days=1), None)),
                       ("sp_preparation_plan", (end, None, 5)), ("sp_reorder_suggestions", (None, 3, 7)),
                       ("sp_ingredient_consumption", (start, end, None)), ("sp_waste_reduction_score", (start, end)),
                       ("sp_outlet_scorecard", (start, end)), ("sp_efficiency_index", (start, end)),
                       ("sp_purchase_analytics", (start, end, None)), ("sp_supplier_reliability", ()),
                       ("sp_peak_hours", (start, end, None)), ("sp_session_utilization", (start, end, None)),
                       ("sp_customer_return_rate", (start, end, None)), ("sp_feedback_intelligence", (start, end, None)),
                       ("sp_attendance_insights", (start, end, None)), ("sp_menu_popularity", (start, end, None)),
                       ("sp_menu_decision_matrix", (start, end, None)), ("sp_detect_anomalies", (14, 2.5))]:
        assert call(db, name, *args) is not None, name


def test_audit_triggers_exist(db):
    rows = query(db, "SELECT COUNT(*) AS n FROM information_schema.TRIGGERS "
                     "WHERE TRIGGER_SCHEMA = DATABASE() AND TRIGGER_NAME LIKE 'trg_audit_%'")
    assert rows[0]["n"] == 45
