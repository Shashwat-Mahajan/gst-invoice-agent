def test_app_imports_and_registers_key_routes():
    from app.main import app

    paths = {route.path for route in app.routes}
    assert "/invoices/upload" in paths
    assert "/invoices/{invoice_id}" in paths
    assert "/invoices/{invoice_id}/file" in paths
    assert "/invoices/{invoice_id}/approve" in paths
    assert "/metrics/corrections" in paths
