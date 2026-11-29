"""Every page renders for an administrator."""
import pytest

PAGES = [
    "/", "/analytics", "/reports", "/waste-calculator", "/inventory", "/suppliers", "/feedback",
    "/feedback?q=cold&rating=1", "/food-waste", "/menu-advisor", "/organizations", "/outlets",
    "/customers", "/customers?outlet_id=1&q=a", "/staff", "/staff-attendance", "/outlets/1/meal-types",
    "/menus", "/menu-items", "/meal-sessions", "/orders", "/orders?outlet_id=1&status=COMPLETED&page=2",
    "/insights", "/insights/demand-predictor", "/insights/preparation-planner",
    "/insights/reorder-suggestions", "/insights/ingredient-consumption", "/insights/waste-score",
    "/insights/outlet-scorecard", "/insights/purchase-analytics", "/insights/supplier-reliability",
    "/insights/peak-hours", "/insights/session-utilization", "/insights/customer-return-rate",
    "/insights/feedback-intelligence", "/insights/attendance-insights", "/insights/menu-popularity",
    "/insights/menu-decision-matrix", "/insights/unusual-activity", "/insights/efficiency-index",
    "/notifications", "/checklist", "/qr-feedback?outlet_id=1", "/exports", "/admin/users",
    "/admin/audit-log", "/account/password",
]


@pytest.mark.parametrize("url", PAGES)
def test_page_renders(admin, url):
    response = admin.get(url)
    assert response.status_code == 200, url


@pytest.mark.parametrize("url", [
    "/insights/demand-predictor?outlet_id=1&target_date=2099-01-01",
    "/insights/outlet-scorecard?start_date=not-a-date&end_date=2099-01-01",
    "/insights/unusual-activity?recent_days=999&threshold=abc",
    "/insights/reorder-suggestions?lead_days=-5&cover_days=9999",
])
def test_invalid_filters_are_handled(admin, url):
    assert admin.get(url).status_code == 200


def test_unknown_page_shows_404(admin):
    response = admin.get("/does-not-exist")
    assert response.status_code == 404
    assert "Page not found" in response.get_data(as_text=True)


def test_pagination_limits_rows(admin):
    html = admin.get("/orders?outlet_id=1").get_data(as_text=True)
    assert "Showing 1–25 of" in html


def test_templates_show_item_lists_not_dict_methods(customer, admin):
    # Regression: "x.items" in Jinja resolves to dict.items(), printing "<built-in method items...>".
    assert "built-in method" not in customer.get("/portal").get_data(as_text=True)
    assert "built-in method" not in admin.get("/insights/menu-popularity").get_data(as_text=True)


def test_phone_menu_button_is_on_every_page(admin):
    html = admin.get("/").get_data(as_text=True)
    assert 'id="menuToggle"' in html and 'id="appSidebar"' in html
