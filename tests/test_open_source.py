from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PIL import Image
from openpyxl import load_workbook

from server.app import create_app
from server.localization import PHRASES, localize_html
from server.snipe import Resolution, SnipeClient, SnipeError


class SettingsSnipeStub:
    def __init__(self):
        self.last_scan = ""

    @staticmethod
    def user_display_name(user):
        return str(user.get("name") or user.get("email") or user.get("id"))

    def list_status_labels(self):
        return [
            {"id": 1, "name": "Deployed", "type": "deployable"},
            {"id": 2, "name": "Ready to Deploy", "type": "deployable"},
            {"id": 3, "name": "Pending", "type": "pending"},
            {"id": 4, "name": "Wydane", "type": "deployable"},
            {"id": 5, "name": "Gotowe", "type": "deployable"},
            {"id": 6, "name": "Serwis", "type": "pending"},
        ]

    def resolve_asset(self, scan_value):
        self.last_scan = scan_value
        asset = {
            "id": 64,
            "asset_tag": "TEST-00064",
            "serial": "SERIAL-64",
            "name": "Test asset",
            "model": {"name": "Test model"},
            "manufacturer": {"name": "Test manufacturer"},
            "status_label": {"name": "Deployed", "status_meta": "Ready"},
        }
        return Resolution("matched", [asset], {64: ["QR Snipe-IT"]})

    @staticmethod
    def checkout_block_reason(_asset):
        return None

    @staticmethod
    def get_status_label_exact(name):
        return {"id": 1, "name": name}

    @staticmethod
    def test_connection():
        return None


@pytest.fixture()
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "ADMIN_USERNAME": "root",
            "ADMIN_PASSWORD": "correct-horse-battery-staple",
            "DATABASE_PATH": str(tmp_path / "bridge.db"),
            "LOGO_PATH": str(tmp_path / "branding" / "logo"),
            "SNIPEIT_BASE_URL": "https://snipe.example.org",
            "SNIPEIT_API_TOKEN": "test-token",
            "APP_LANGUAGE": "en",
            "CSRF_ENABLED": True,
            "DATABASE_BACKUP_INTERVAL_HOURS": 0,
            "SESSION_COOKIE_SECURE": False,
        },
        snipe_client=SettingsSnipeStub(),
    )


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf(body: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', body)
    assert match
    return match.group(1)


def admin_login(client):
    token = csrf(client.get("/login").get_data(as_text=True))
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "username": "root",
            "password": "correct-horse-battery-staple",
        },
        follow_redirects=True,
    )


def test_health_and_fresh_terminal(client):
    assert client.get("/healthz").json["version"] == "1.0.0"
    terminal = client.get("/terminal", follow_redirects=True)
    body = terminal.get_data(as_text=True)
    assert terminal.status_code == 200
    assert "SCAN PAIRING QR" in body
    assert "SNIPE BRIDGE" in body


def test_bootstrap_admin_and_settings_access(client):
    assert client.get("/admin/settings").status_code == 302
    page = admin_login(client)
    assert page.status_code == 200
    settings = client.get("/admin/settings")
    assert settings.status_code == 200
    body = settings.get_data(as_text=True)
    assert "Application settings" in body
    assert "info-tip" in body
    assert "favicon.png" in body
    assert "Accent" not in body
    assert 'name="snipeit_status_checkout"' in body
    assert "Microsoft Entra ID" in body
    assert "/auth/oidc/callback" in body


def test_invalid_admin_password_is_rejected(client):
    token = csrf(client.get("/login").get_data(as_text=True))
    response = client.post(
        "/login",
        data={"csrf_token": token, "username": "root", "password": "wrong"},
        follow_redirects=True,
    )
    assert "Invalid administrator username or password" in response.get_data(as_text=True)


def test_settings_persist_and_reconfigure_branding(client, app):
    admin_login(client)
    token = csrf(client.get("/admin/settings").get_data(as_text=True))
    image = Image.new("RGB", (32, 16), "#123456")
    payload = io.BytesIO()
    image.save(payload, "PNG")
    payload.seek(0)
    response = client.post(
        "/admin/settings",
        data={
            "csrf_token": token,
            "app_name": "Asset Desk",
            "terminal_title": "ASSET DESK",
            "organization_name": "Example Foundation",
            "app_language": "pl",
            "primary_color": "#112233",
            "header_color": "#101010",
            "snipeit_base_url": "https://assets.example.org/",
            "snipeit_api_token": "new-token",
            "snipeit_custom_field": "_snipeit_inventory_1",
            "snipeit_status_checkout": "Wydane",
            "snipeit_status_ready": "Gotowe",
            "snipeit_status_service": "Serwis",
            "identity_provider_type": "google",
            "identity_provider_name": "Google Workspace",
            "oidc_discovery_url": "https://accounts.google.com/.well-known/openid-configuration",
            "oidc_client_id": "client-id",
            "oidc_client_secret": "client-secret",
            "oidc_redirect_uri": "https://bridge.example.org/auth/oidc/callback",
            "identity_allowed_domains": "example.org",
            "oidc_scopes": "openid profile email",
            "oidc_email_claim": "email",
            "oidc_groups_claim": "groups",
            "oidc_admin_groups": "bridge-admins",
            "logo": (payload, "logo.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert app.config["APP_NAME"] == "Asset Desk"
    assert app.config["SNIPEIT_BASE_URL"] == "https://assets.example.org"
    assert app.extensions["store"].get_settings()["terminal_title"] == "ASSET DESK"
    polish_body = response.get_data(as_text=True)
    assert "Ustawienia aplikacji" in polish_body
    assert "Zapisz ustawienia" in polish_body
    assert "Application settings" not in polish_body
    assert "operator-toast-success" in polish_body
    assert "}, 4000);" in polish_body
    logo = client.get("/branding/logo")
    assert logo.status_code == 200
    assert logo.mimetype == "image/png"


def test_settings_never_expose_api_token_and_support_preserve_replace_clear(client, app):
    admin_login(client)
    page = client.get("/admin/settings").get_data(as_text=True)
    assert "test-token" not in page
    assert "•" * 12 in page

    def settings_payload(token_value: str, clear: bool = False):
        body = client.get("/admin/settings").get_data(as_text=True)
        data = {
            "csrf_token": csrf(body),
            "app_name": "Snipe Bridge",
            "terminal_title": "SNIPE BRIDGE",
            "organization_name": "Example",
            "app_language": "en",
            "primary_color": "#FFCD05",
            "header_color": "#202124",
            "snipeit_base_url": "https://snipe.example.org",
            "snipeit_api_token": token_value,
            "snipeit_custom_field": "",
            "snipeit_status_checkout": "Deployed",
            "snipeit_status_ready": "Ready to Deploy",
            "snipeit_status_service": "Pending",
            "identity_provider_type": "generic",
            "identity_provider_name": "Company SSO",
            "oidc_discovery_url": "https://id.example.org/.well-known/openid-configuration",
            "oidc_client_id": "client-id",
            "oidc_client_secret": "",
            "oidc_redirect_uri": "https://bridge.example.org/auth/oidc/callback",
            "identity_allowed_domains": "example.org",
            "oidc_scopes": "openid profile email",
            "oidc_email_claim": "email",
            "oidc_groups_claim": "groups",
            "oidc_admin_groups": "bridge-admins",
        }
        if clear:
            data["clear_snipeit_api_token"] = "1"
        return data

    client.post("/admin/settings", data=settings_payload("•" * 12))
    assert app.extensions["store"].get_settings()["snipeit_api_token"] == "test-token"
    client.post("/admin/settings", data=settings_payload("replacement-secret"))
    page = client.get("/admin/settings").get_data(as_text=True)
    assert "replacement-secret" not in page
    assert app.extensions["store"].get_settings()["snipeit_api_token"] == "replacement-secret"
    client.post("/admin/settings", data=settings_payload("•" * 12, clear=True))
    assert app.extensions["store"].get_settings()["snipeit_api_token"] == ""


def test_saved_settings_are_refreshed_on_every_worker_request(tmp_path):
    database = tmp_path / "shared.db"
    config = {
        "TESTING": True,
        "SECRET_KEY": "test",
        "ADMIN_PASSWORD": "test",
        "DATABASE_PATH": str(database),
        "DATABASE_BACKUP_INTERVAL_HOURS": 0,
    }
    first = create_app(config)
    second = create_app(config)
    first.extensions["store"].set_settings(
        {"primary_color": "#663399", "app_language": "pl"}
    )
    second.test_client().get("/healthz")
    assert second.config["PRIMARY_COLOR"] == "#663399"
    assert second.config["APP_LANGUAGE"] == "pl"


def test_non_admin_google_session_cannot_open_settings(client):
    with client.session_transaction() as session:
        session["operator_authenticated"] = True
        session["operator_name"] = "Operator"
        session["operator_email"] = "operator@example.org"
        session["operator_auth_method"] = "google"
    assert client.get("/admin/settings").status_code == 403


def test_settings_never_expose_oidc_secret_and_preserve_mask(client, app):
    app.config["OIDC_CLIENT_SECRET"] = "configured-client-secret"
    app.extensions["store"].set_settings(
        {"oidc_client_secret": "configured-client-secret"}
    )
    admin_login(client)
    page = client.get("/admin/settings").get_data(as_text=True)
    assert "configured-client-secret" not in page
    assert "•" * 12 in page


def test_oidc_admin_group_grants_settings_access(client, app):
    app.config["OIDC_ADMIN_GROUPS"] = "bridge-admins"
    with client.session_transaction() as session:
        session["operator_authenticated"] = True
        session["operator_name"] = "OIDC Admin"
        session["operator_email"] = "oidc@example.org"
        session["operator_auth_method"] = "oidc"
        session["identity_groups"] = ["bridge-admins"]
    assert client.get("/admin/settings").status_code == 200


def test_english_operator_and_terminal_do_not_mix_reported_phrases(client):
    operator = admin_login(client).get_data(as_text=True)
    assert "Scan this code with the terminal" in operator
    assert "The code is single-use. It expires in" in operator
    assert "Then you choose an operation in the menu." in operator
    assert "Connect terminal, aby" not in operator
    terminal = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    assert "SCAN PAIRING QR" in terminal
    assert "ZESKANUJ QR PAROWANIA" not in terminal


def test_polish_localization_preserves_asset_tag_and_complete_list_words():
    polish = localize_html(
        "Asset Tag | UAM Asset Tag | REMOVE FROM LIST? | REMOVE FROM LIST",
        "pl",
    )
    assert polish == "Asset Tag | UAM Asset Tag | USUNĄĆ Z LISTY? | USUŃ Z LISTY"
    assert "Sprzęt Tag" not in polish
    assert "LISTAY" not in polish


def test_terminal_keeps_scan_focus_supports_mc31xx_keys_and_hides_scan_hint(client):
    body = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    assert 'onblur="schedulePrimaryFocus()"' in body
    assert "keyCode == 114 || keyCode == 125" in body
    assert "keyCode == 115 || keyCode == 126" in body
    assert "document.onkeydown = handleTerminalKey;" in body
    assert "document.onkeypress = handleTerminalKey;" not in body
    assert "Asset Tag / Serial / UAM Asset Tag / QR" not in body


def test_printable_r_and_s_cannot_trigger_mc31xx_actions_during_scan(client):
    body = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    ready = body.split("function terminalReady() {", 1)[1].split("</script>", 1)[0]
    assert "document.onkeydown = handleTerminalKey;" in ready
    assert "document.onkeypress" not in ready
    # IE Mobile reports lowercase r/s as character codes 114/115 on keypress.
    # The global hardware handler must never receive that event type.
    assert '"r" is 114' in ready
    assert '"s" is 115' in ready


def test_terminal_blocks_native_enter_submit_until_scan_value_is_stable(client):
    body = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    assert "var scanSubmitAuthorized = false;" in body
    assert "scanSubmitTimer = window.setTimeout(checkScanStability, 250);" in body
    assert "if (scanStablePasses >= 4)" in body
    assert "if (!scanSubmitAuthorized)" in body
    assert 'onclick="return authorizeScanButton()"' in body


def test_terminal_does_not_submit_during_a_pause_between_scan_characters(client):
    body = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    handler = body.split("function handleScanEnter(eventObject) {", 1)[1].split(
        "function makeStatusRequest()", 1
    )[0]
    enter_branch, ordinary_character_branch = handler.split(
        "return stopKey(eventValue);", 1
    )
    assert "scheduleScanSubmit();" in enter_branch
    assert "if (scanSubmitTimer !== null)" in ordinary_character_branch
    assert ordinary_character_branch.count("scheduleScanSubmit();") == 0


def test_terminal_shortens_hardware_qr_before_legacy_form_submission(client):
    body = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    assert "function shortenHardwareQrBeforeSubmit()" in body
    assert "marker = lower.indexOf('/hardware/');" in body
    assert "item.value = '/hardware/' + assetId;" in body
    assert body.count("shortenHardwareQrBeforeSubmit();") >= 3


def test_terminal_status_reflects_mode_change_and_forces_fresh_response(client, app):
    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    access_token = terminal.pop("_access_token")
    cookie_name = "stb_terminal_" + terminal_id.replace("-", "")
    client.set_cookie(cookie_name, access_token, domain="localhost")
    paired = store.pair_terminal_setup(
        terminal["pair_code"], "Operator", 1, "operator@example.org"
    )
    assert paired is not None

    first = client.get(f"/terminal/status?t={terminal_id}")
    assert first.status_code == 200
    assert first.get_data(as_text=True).startswith("paired:setup:0:0:-:")
    assert first.headers["Cache-Control"].startswith("no-store")
    assert first.headers["Pragma"] == "no-cache"

    changed = store.reconfigure_terminal_return(
        terminal_id, "ready", "Operator", 1, "operator@example.org", False
    )
    assert changed is not None
    second = client.get(f"/terminal/status?t={terminal_id}")
    assert second.get_data(as_text=True).startswith("paired:checkin:0:0:ready:")
    terminal_page = client.get(f"/terminal?t={terminal_id}").get_data(as_text=True)
    assert "SCAN RETURNED ASSET" in terminal_page


def test_terminal_activity_heartbeat_does_not_change_screen_signature(client, app):
    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    access_token = terminal.pop("_access_token")
    client.set_cookie(
        "stb_terminal_" + terminal_id.replace("-", ""),
        access_token,
        domain="localhost",
    )
    assert store.pair_terminal_setup(
        terminal["pair_code"], "Operator", 1, "operator@example.org"
    )
    before = client.get(f"/terminal/status?t={terminal_id}").get_data(as_text=True)
    before_record = store.get_terminal(terminal_id)
    response = client.post(f"/terminal/touch?t={terminal_id}")
    after = client.get(f"/terminal/status?t={terminal_id}").get_data(as_text=True)
    after_record = store.get_terminal(terminal_id)
    assert response.status_code == 204
    assert after == before
    assert after_record["updated_at"] == before_record["updated_at"]
    assert after_record["last_activity_at"] >= before_record["last_activity_at"]


def test_terminal_document_disables_cache_and_mode_reload_uses_unique_url(client):
    response = client.get("/terminal", follow_redirects=True)
    body = response.get_data(as_text=True)
    assert response.headers["Cache-Control"].startswith("no-store")
    assert response.headers["Pragma"] == "no-cache"
    assert "function reloadTerminalDocument()" in body
    assert "?t={{ terminal_id }}" not in body
    assert "&_=' + new Date().getTime()" in body


def test_full_terminal_scan_resolves_hardware_url_segment(client, app):
    class QrResponse:
        status_code = 200

        @staticmethod
        def json():
            return {
                "id": 64,
                "asset_tag": "IT-0064",
                "serial": "SN-0064",
                "model": {"name": "Test model"},
                "status_label": {"name": "Ready", "status_meta": "Ready"},
                "assigned_to": None,
            }

    class QrSession:
        def __init__(self):
            self.urls = []

        def request(self, _method, url, **_kwargs):
            self.urls.append(url)
            assert url.endswith("/api/v1/hardware/64")
            return QrResponse()

    qr_client = SnipeClient("https://configured.example", "token", "")
    qr_session = QrSession()
    qr_client.session = qr_session
    app.extensions["snipe"].resolve_asset = qr_client.resolve_asset

    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    access_token = terminal.pop("_access_token")
    assert store.pair_terminal_setup(
        terminal["pair_code"], "Operator", 1, "operator@example.org", "en"
    )
    assert store.reconfigure_terminal_checkout(
        terminal_id,
        77,
        "Recipient",
        "recipient@example.org",
        "Operator",
        1,
        "operator@example.org",
        False,
    )
    client.set_cookie(
        "stb_terminal_" + terminal_id.replace("-", ""),
        access_token,
        domain="localhost",
    )
    scanned_value = (
        "prefix https://another-snipe.example/tenant/hardware/64/details?from=qr suffix"
    )
    response = client.post(
        f"/terminal/scan?t={terminal_id}&field=code",
        data={"code": scanned_value},
    )
    assert response.status_code == 302
    assert qr_session.urls == ["https://configured.example/api/v1/hardware/64"]
    assert store.get_pending(terminal_id)["asset"]["id"] == 64
    confirmation = client.get(response.headers["Location"]).get_data(as_text=True)
    assert 'id="primary" class="button half confirm" type="submit" value="CHECK OUT"' in confirmation
    assert "IT-0064" in confirmation


def test_operator_pairing_status_unlocks_operation_selection(client, app):
    admin_login(client)
    client.get("/")
    with client.session_transaction() as session:
        token = session["pending_pair_token"]
    terminal = app.extensions["store"].create_terminal()
    claimed = app.extensions["store"].claim_pair_request(
        token, terminal["terminal_id"]
    )
    assert claimed is not None
    status = client.get("/operator/pairing-qr/status")
    assert status.json["status"] == "paired"
    panel = client.get("/").get_data(as_text=True)
    assert "Choose operation" in panel


def test_pairing_qr_image_is_valid_svg_and_expires_after_claim(client, app):
    admin_login(client)
    with client.session_transaction() as session:
        token = session["pending_pair_token"]
    response = client.get("/operator/pairing-qr/image", query_string={"token": token})
    assert response.status_code == 200
    assert response.mimetype == "image/svg+xml"
    root = ET.fromstring(response.data)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.findall(".//{http://www.w3.org/2000/svg}rect")
    assert response.headers["Cache-Control"] == "no-store"
    terminal = app.extensions["store"].create_terminal()
    assert app.extensions["store"].claim_pair_request(token, terminal["terminal_id"])
    expired = client.get("/operator/pairing-qr/image", query_string={"token": token})
    assert expired.status_code in (404, 410)


@pytest.mark.parametrize("source_format", ["PNG", "JPEG"])
def test_terminal_image_is_scaled_jpeg_with_white_margins(client, app, monkeypatch, source_format):
    source = Image.new("RGBA" if source_format == "PNG" else "RGB", (160, 80), "red")
    if source_format == "PNG":
        source.putpixel((0, 0), (0, 0, 0, 0))
    payload = io.BytesIO()
    source.save(payload, source_format)
    snipe = app.extensions["snipe"]
    monkeypatch.setattr(snipe, "asset_image_url", lambda asset: "https://example.invalid/image", raising=False)
    monkeypatch.setattr(snipe, "fetch_asset_image", lambda asset: payload.getvalue(), raising=False)
    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    client.set_cookie("stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"])
    store.set_pending(terminal_id, {"id": 64}, "TEST-64", ["Asset Tag"], None)
    response = client.get("/terminal/image", query_string={"t": terminal_id, "asset": 64})
    assert response.status_code == 200
    assert response.mimetype == "image/jpeg"
    with Image.open(io.BytesIO(response.data)) as result:
        result.load()
        assert result.format == "JPEG"
        assert result.size == (78, 72)
        assert result.mode == "RGB"
        assert all(channel >= 240 for channel in result.getpixel((39, 2)))
        red, green, blue = result.getpixel((39, 36))
        assert red > 200 and green < 30 and blue < 30


def test_dynamic_server_messages_are_localized_as_complete_phrases():
    english = localize_html(
        "Brak statusu „Wydane” w Snipe-IT. Lokalnie: Awaryjne logowanie administratora PIN-em.",
        "en",
    )
    assert "Missing status „Wydane” in Snipe-IT." in english
    assert "Legacy administrator PIN sign-in." in english
    assert (
        localize_html("Terminal przełączony do wydania dla: Jan Kowalski.", "en")
        == "Terminal switched to checkout for: Jan Kowalski."
    )
    assert "No asset found for code:" not in localize_html(
        "Nie znaleziono sprzętu dla zeskanowanego kodu.", "en"
    )
    assert (
        localize_html(
            "Sprzęt nie jest przypisany. Nie można go przyjąć.", "en"
        )
        == "The asset is not assigned and cannot be returned."
    )
    assert (
        localize_html("Zakończono masowe wydanie:", "en")
        == "Completed batch checkout:"
    )
    assert (
        localize_html("Zakończono masowy zwrot:", "en")
        == "Completed batch return:"
    )


def test_localization_handles_quantities_and_text_after_protected_tags():
    assert localize_html("ZATWIERDŹ LISTĘ (1 SZT.)", "en") == (
        "CONFIRM LIST (1 ITEM)"
    )
    assert localize_html("ZATWIERDŹ LISTĘ (3 SZT.)", "en") == (
        "CONFIRM LIST (3 ITEMS)"
    )
    assert localize_html("1 szt.", "en") == "1 item"
    assert localize_html("8 szt.", "en") == "8 items"
    assert localize_html("CONFIRM LIST (1 ITEM)", "pl") == (
        "ZATWIERDŹ LISTĘ (1 SZT.)"
    )
    assert localize_html("CONFIRM LIST (8 ITEMS)", "pl") == (
        "ZATWIERDŹ LISTĘ (8 SZT.)"
    )
    assert localize_html(
        '<option value="ready">Gotowy do wydania</option>', "en"
    ) == '<option value="ready">Ready to deploy</option>'


def test_all_template_ui_literals_have_an_english_translation():
    polish_ui = re.compile(
        r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]"
        r"|\b(?:aby|albo|anuluj|brak|jest|kod|krok|listy|może|nie|odbiorca|"
        r"oczekiwanie|operacji|parowania|połącz|przejdź|sprzęt|terminala|"
        r"urządzeń|wpisów|wybierz|wygaśnie|zapisz|zeskanuj|został|zwrotu|szt)\b",
        re.IGNORECASE,
    )
    templates = Path(__file__).parents[1] / "server" / "templates"
    for path in sorted(templates.glob("*.html")):
        source = path.read_text(encoding="utf-8")
        for expression in (
            "{{ total }}",
            "{{ batch_items|length }}",
            "{{ message_count }}",
        ):
            source = source.replace(expression, "1")
        translated = localize_html(source, "en")
        translated = re.sub(r"{[#%].*?[#%]}|{{.*?}}", " ", translated, flags=re.S)
        translated = re.sub(r"/\*.*?\*/", " ", translated, flags=re.S)
        assert not polish_ui.search(translated), (
            f"Untranslated Polish UI text remains in {path.name}"
        )


def test_english_batch_terminal_uses_english_singular_item(client, app):
    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    access_token = terminal.pop("_access_token")
    assert store.pair_terminal_setup(
        terminal["pair_code"], "Operator", 1, "operator@example.org", "en"
    )
    assert store.reconfigure_terminal_checkout(
        terminal_id,
        77,
        "Recipient",
        "recipient@example.org",
        "Operator",
        1,
        "operator@example.org",
        True,
    )
    assert store.add_batch_item(
        terminal_id,
        {
            "asset": {
                "id": 64,
                "asset_tag": "TEST-00064",
                "serial": "SERIAL-64",
                "name": "Test asset",
                "model": {"name": "Test model"},
            },
            "scan_value": "TEST-00064",
            "match_fields": "Asset Tag",
        },
    )
    client.set_cookie(
        "stb_terminal_" + terminal_id.replace("-", ""),
        access_token,
        domain="localhost",
    )
    body = client.get(f"/terminal?t={terminal_id}").get_data(as_text=True)
    assert "CONFIRM LIST (1 ITEM)" in body
    assert "1 item" in body
    assert "szt." not in body.lower()
    assert "SZT." not in body


def test_translation_catalog_is_unique_and_round_trips_every_phrase():
    polish = [source for source, _target in PHRASES]
    english = [target for _source, target in PHRASES]
    assert len(polish) == len(set(polish))
    assert len(english) == len(set(english))
    for source, target in PHRASES:
        assert localize_html(source, "en") == target
        assert localize_html(target, "pl") == source


def test_reported_terminal_phrases_are_complete_in_both_languages():
    assert localize_html("PARUJ", "en") == "PAIR"
    assert (
        localize_html("Kod QR wygasł albo został już użyty.", "en")
        == "The QR code has expired or has already been used."
    )
    assert localize_html("Serial Number", "pl") == "Numerze Seryjnym"
    assert localize_html("TRYB ZWROTU", "en") == "RETURN MODE"
    assert "Sprzęt Tag" not in localize_html("Asset Tag", "pl")


def test_language_choice_is_kept_for_operator_and_isolated_between_clients(app):
    polish_client = app.test_client()
    polish_client.get("/language/pl?next=/login")
    assert "Zaloguj się" in polish_client.get("/login").get_data(as_text=True)
    admin_login(polish_client)
    assert "Historia operacji" in polish_client.get("/").get_data(as_text=True)

    english_client = app.test_client()
    assert "Sign in" in english_client.get("/login").get_data(as_text=True)
    assert "Zaloguj się" not in english_client.get("/login").get_data(as_text=True)


def test_qr_pairing_propagates_operator_language_to_terminal(client, app):
    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    access_token = terminal.pop("_access_token")
    token = store.create_pair_request(
        "setup", False, "Operator", 1, "operator@example.org", language="pl"
    )
    cookie_name = "stb_terminal_" + terminal_id.replace("-", "")
    client.set_cookie(cookie_name, access_token, domain="localhost")
    response = client.post(
        f"/terminal/pair-qr?t={terminal_id}&field=pairing_code",
        data={"pairing_code": f"STBPAIR1:{token}"},
    )
    assert response.status_code == 302
    assert store.get_terminal(terminal_id)["language"] == "pl"
    body = client.get(f"/terminal?t={terminal_id}").get_data(as_text=True)
    assert "TERMINAL SPAROWANY" in body
    assert "TERMINAL CONNECTED" not in body


def test_long_asset_qr_reaches_snipe_it_resolver_without_truncation(client, app):
    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    access_token = terminal.pop("_access_token")
    assert store.pair_terminal_setup(
        terminal["pair_code"], "Operator", 1, "operator@example.org", "en"
    )
    assert store.reconfigure_terminal_checkout(
        terminal_id,
        77,
        "Recipient",
        "recipient@example.org",
        "Operator",
        1,
        "operator@example.org",
        False,
    )
    cookie_name = "stb_terminal_" + terminal_id.replace("-", "")
    client.set_cookie(cookie_name, access_token, domain="localhost")
    scanned_url = "https://snipe.example.org/hardware/64?scanner_payload=" + "a" * 900
    response = client.post(
        f"/terminal/scan?t={terminal_id}&field=code",
        data={"code": scanned_url},
    )
    assert response.status_code == 302
    assert app.extensions["snipe"].last_scan == scanned_url
    assert store.get_pending(terminal_id)["scan_value"] == scanned_url


def test_status_refresh_uses_four_second_popup(client):
    admin_login(client)
    settings = client.get("/admin/settings").get_data(as_text=True)
    response = client.post(
        "/admin/settings/refresh-statuses",
        data={"csrf_token": csrf(settings)},
        follow_redirects=True,
    )
    body = response.get_data(as_text=True)
    assert "Refreshed the Snipe-IT status list: 6." in body
    assert "operator-toast-success" in body
    assert "}, 4000);" in body


def test_login_description_and_identity_warning_can_be_disabled(client, app):
    app.config["LOGIN_DESCRIPTION_ENABLED"] = "0"
    app.config["SHOW_IDENTITY_CONFIG_WARNING"] = "0"
    body = client.get("/login").get_data(as_text=True)
    assert "speed up checkouts and returns" not in body
    assert "Identity-provider sign-in requires" not in body


def test_snipe_status_option_values_are_not_translated(client):
    admin_login(client)
    client.get("/language/pl?next=/admin/settings")
    body = client.get("/admin/settings").get_data(as_text=True)
    assert 'value="Ready to Deploy"' in body
    assert "Ustawienia aplikacji" in body


def test_operator_and_terminal_views_have_reciprocal_screen_guards(client):
    admin_login(client)
    operator = client.get("/").get_data(as_text=True)
    assert 'id="operator-screen-guard"' in operator
    assert 'href="/terminal"' in operator
    terminal = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    assert 'id="terminal-screen-guard"' in terminal
    assert "OPEN OPERATOR PANEL" in terminal


def test_operator_page_on_windows_ce_renders_only_fixed_terminal_guard(client):
    body = client.get(
        "/login",
        headers={"User-Agent": "Mozilla/4.0 (compatible; MSIE 6.0; Windows CE; MC319Z)"},
    ).get_data(as_text=True)
    assert '<body class="operator-guard-active">' in body
    assert 'id="operator-screen-guard"' in body
    assert 'class="login-grid"' not in body
    assert 'name="username"' not in body
    assert 'name="password"' not in body


def test_unpaired_terminal_language_switch_is_inside_header(client):
    body = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    header_start = body.index('class="header-table"')
    header_end = body.index("</table>", header_start)
    switch = body.index('class="terminal-language-switch"')
    pairing_panel = body.index('class="panel center pairing-panel"')
    assert header_start < switch < header_end < pairing_panel


def test_settings_show_only_description_for_current_interface_language(client):
    admin_login(client)
    english = client.get("/admin/settings").get_data(as_text=True)
    assert "Sign-in page description" in english
    assert "Opis na stronie logowania" not in english
    assert 'type="hidden" name="login_description_pl"' in english

    client.get("/language/pl?next=/admin/settings")
    polish = client.get("/admin/settings").get_data(as_text=True)
    assert "Opis na stronie logowania" in polish
    assert "Sign-in page description" not in polish
    assert 'type="hidden" name="login_description_en"' in polish


def test_local_admin_audit_message_matches_username_password_login(client):
    admin_login(client)
    body = client.get("/operator/logs").get_data(as_text=True)
    assert "Local administrator sign-in with username and password." in body
    assert "Legacy administrator PIN sign-in." not in body


def test_operation_exports_follow_the_operator_language(client):
    admin_login(client)
    csv_response = client.get("/operator/logs/export/csv")
    csv_body = csv_response.get_data().decode("utf-8-sig")
    assert "operation-log-" in csv_response.headers["Content-Disposition"]
    assert csv_body.startswith("Time;Result;Operation;Asset Tag;Scanned code;")
    assert "Local administrator sign-in with username and password." in csv_body
    assert "Czas;Wynik;Operacja" not in csv_body

    xlsx_response = client.get("/operator/logs/export/xlsx")
    workbook = load_workbook(io.BytesIO(xlsx_response.get_data()), read_only=True)
    assert workbook.active.title == "Operation log"
    assert workbook.active.cell(1, 1).value == "Time"
    assert workbook.active.cell(1, 11).value == "Message"

    client.get("/language/pl?next=/operator/logs")
    polish_response = client.get("/operator/logs/export/csv")
    polish_body = polish_response.get_data().decode("utf-8-sig")
    assert "dziennik-operacji-" in polish_response.headers["Content-Disposition"]
    assert polish_body.startswith("Czas;Wynik;Operacja;Asset Tag;Kod skanu;")
    assert "Lokalne logowanie administratora loginem i hasłem." in polish_body


def test_rc1_organization_specific_custom_field_is_cleared(tmp_path):
    database = tmp_path / "legacy-rc1.db"
    first = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "ADMIN_PASSWORD": "test",
            "DATABASE_PATH": str(database),
            "DATABASE_BACKUP_INTERVAL_HOURS": 0,
        }
    )
    first.extensions["store"].set_settings(
        {"snipeit_custom_field": "_snipeit_uam_asset_tag_7"}
    )
    second = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "ADMIN_PASSWORD": "test",
            "DATABASE_PATH": str(database),
            "DATABASE_BACKUP_INTERVAL_HOURS": 0,
        }
    )
    assert second.config["SNIPEIT_CUSTOM_FIELD"] == ""
    assert second.extensions["store"].get_settings()["snipeit_custom_field"] == ""


def test_settings_form_keeps_stored_values_in_both_languages(client, app):
    app.config["IDENTITY_PROVIDER_NAME"] = "Identity Provider"
    app.config["ORGANIZATION_NAME"] = "Settings Page"
    admin_login(client)
    for language, heading in (
        ("en", "Application settings"),
        ("pl", "Ustawienia aplikacji"),
    ):
        client.get(f"/language/{language}?next=/admin/settings")
        body = client.get("/admin/settings").get_data(as_text=True)
        assert heading in body
        assert 'name="identity_provider_name" value="Identity Provider"' in body
        assert 'name="organization_name" value="Settings Page"' in body


def test_operator_steps_are_localized_and_navigation_is_on_every_page(client):
    admin_login(client)
    for language, step, navigation in (
        ("en", "Scan this code with the terminal", "Operation history"),
        ("pl", "Zeskanuj ten kod terminalem", "Historia operacji"),
    ):
        client.get(f"/language/{language}?next=/")
        assert step in client.get("/").get_data(as_text=True)
        for path in ("/", "/operator/logs", "/admin/settings", "/operator/pairing-qr"):
            assert navigation in client.get(path).get_data(as_text=True)


@pytest.mark.parametrize(
    ("primary", "expected"), [("#FFCD05", "#151515"), ("#102A6B", "#ffffff")]
)
def test_button_text_contrasts_with_the_configured_brand_color(
    client, app, primary, expected
):
    app.config["PRIMARY_COLOR"] = primary
    body = client.get("/login").get_data(as_text=True)
    assert f"--on-primary:{expected}" in body


def paired_operator(client, app):
    """Sign in and pair a terminal. Returns its ID and the panel body."""
    admin_login(client)
    terminal = app.extensions["store"].create_terminal()
    body = client.get("/").get_data(as_text=True)
    client.post(
        "/operator/pair-code",
        data={"csrf_token": csrf(body), "pair_code": terminal["pair_code"]},
    )
    return terminal["terminal_id"], client.get("/").get_data(as_text=True)


def start_return(client, terminal_id, body, key, choice="ready", batch="1"):
    return client.post(
        "/operator/reconfigure",
        data={
            "csrf_token": csrf(body),
            "idempotency_key": key,
            "terminal_id": terminal_id,
            "operation": "checkin",
            "batch_mode": batch,
            "return_choice": choice,
        },
    )


def test_double_tap_runs_an_operation_once_and_keeps_scanned_items(client, app):
    store = app.extensions["store"]
    terminal_id, body = paired_operator(client, app)
    assert start_return(client, terminal_id, body, "a" * 32).status_code == 302
    store.add_batch_item(terminal_id, {"asset": {"id": 64}})

    repeated = start_return(client, terminal_id, body, "a" * 32)
    assert repeated.status_code == 302
    assert len(store.get_batch_items(terminal_id)) == 1
    changes = [r for r in store.recent_logs() if r["action"] == "mode_change"]
    assert len(changes) == 1

    # A new form, or another choice in the same form, is a new action.
    start_return(client, terminal_id, body, "a" * 32, choice="service")
    assert store.get_terminal(terminal_id)["return_choice"] == "service"
    start_return(client, terminal_id, body, "b" * 32)
    assert store.get_terminal(terminal_id)["return_choice"] == "ready"


def test_repeated_pairing_restores_the_session_of_the_lost_response(client, app):
    admin_login(client)
    terminal = app.extensions["store"].create_terminal()
    body = client.get("/").get_data(as_text=True)
    before = client.get_cookie("session").value
    data = {
        "csrf_token": csrf(body),
        "idempotency_key": "c" * 32,
        "pair_code": terminal["pair_code"],
    }
    client.post("/operator/pair-code", data=data)
    # The browser drops the first response, and with it the new cookie.
    client.set_cookie("session", before)
    client.post("/operator/pair-code", data=data)
    assert terminal["terminal_id"] in client.get("/").get_data(as_text=True)


def test_undo_restores_the_previous_operation_with_its_list(client, app):
    store = app.extensions["store"]
    terminal_id, body = paired_operator(client, app)
    start_return(client, terminal_id, body, "a" * 32)
    store.add_batch_item(terminal_id, {"asset": {"id": 64}})
    start_return(client, terminal_id, body, "b" * 32, "service", "0")
    assert store.get_batch_items(terminal_id) == []

    page = client.get("/").get_data(as_text=True)
    assert 'action="/operator/undo"' in page and ">Undo<" in page
    response = client.post(
        "/operator/undo", data={"csrf_token": csrf(page)}, follow_redirects=True
    )
    assert "Operation change undone." in response.get_data(as_text=True)
    restored = store.get_terminal(terminal_id)
    assert (restored["return_choice"], restored["batch_mode"]) == ("ready", 1)
    assert len(store.get_batch_items(terminal_id)) == 1


def test_undo_never_discards_work_started_on_the_terminal(client, app):
    store = app.extensions["store"]
    terminal_id, body = paired_operator(client, app)
    start_return(client, terminal_id, body, "a" * 32)
    store.add_batch_item(terminal_id, {"asset": {"id": 64}})
    client.get("/language/pl?next=/")
    page = client.get("/").get_data(as_text=True)
    assert "Teraz skanuj terminalem" in page
    assert ">Cofnij<" not in page
    # A page opened earlier may still offer it, so the server has to refuse too.
    response = client.post(
        "/operator/undo", data={"csrf_token": csrf(page)}, follow_redirects=True
    )
    assert "Nie można już cofnąć tej zmiany." in response.get_data(as_text=True)
    assert store.get_terminal(terminal_id)["operation_mode"] == "checkin"
    assert len(store.get_batch_items(terminal_id)) == 1


def test_history_filters_are_localized(client):
    admin_login(client)
    for language, label in (("en", ">Filters<"), ("pl", ">Filtry<")):
        client.get(f"/language/{language}?next=/operator/logs")
        assert label in client.get("/operator/logs").get_data(as_text=True)


def test_operator_pages_load_nothing_from_outside_the_installation(client, app):
    pages = [client.get("/login").get_data(as_text=True)]
    admin_login(client)
    for path in ("/", "/operator/logs", "/admin/settings", "/operator/pairing-qr"):
        pages.append(client.get(path).get_data(as_text=True))
    loading = re.compile(r"<(?:link|script|img|iframe)\b[^>]*\b(?:href|src)=\"([^\"]+)")
    for page in pages:
        for address in loading.findall(page):
            assert address.startswith("/") and not address.startswith("//"), address

    static = Path(app.static_folder)
    for sheet in (static / "operator.css", static / "fonts" / "fonts.css"):
        for address in re.findall(r"url\(\"([^\"]+)", sheet.read_text("utf-8")):
            if not address.startswith("data:"):
                assert (sheet.parent / address).is_file(), address


def test_panel_shows_what_the_terminal_is_set_to_do(client, app):
    terminal_id, body = paired_operator(client, app)
    assert "Choose operation" in body
    app.extensions["store"].reconfigure_terminal_checkout(
        terminal_id, 7, "Status Page", "status@example.org", "root", batch_mode=True
    )
    for language, heading, operation in (
        ("en", "Now scan with the terminal", "Batch checkout"),
        ("pl", "Teraz skanuj terminalem", "Masowe wydanie"),
    ):
        client.get(f"/language/{language}?next=/")
        page = client.get("/").get_data(as_text=True)
        assert heading in page and f"<dd>{operation}</dd>" in page
        # The recipient is data, even when it looks like interface text.
        assert "Status Page" in page
        current = re.findall(r'aria-current="page" href="([^"]+)"', page)
        assert current == ["/?mode=checkout&amp;batch=1"]


def test_undo_time_runs_out(client, app, monkeypatch):
    store = app.extensions["store"]
    terminal_id, body = paired_operator(client, app)
    start_return(client, terminal_id, body, "a" * 32)
    assert client.get("/operator/active-terminal/status").json["undo_seconds"] > 0
    created_at = store.get_terminal(terminal_id)["updated_at"]
    monkeypatch.setattr("server.storage.time.time", lambda: created_at + 31)
    assert client.get("/operator/active-terminal/status").json["undo_seconds"] == 0


def test_operations_are_unavailable_until_a_terminal_is_paired(client, app):
    admin_login(client)
    for path in ("/", "/operator/logs"):
        page = client.get(path).get_data(as_text=True)
        assert page.count('aria-disabled="true"') == 4
        assert "mode=checkout" not in page
    paired_operator(client, app)
    assert "mode=checkout" in client.get("/operator/logs").get_data(as_text=True)


@pytest.fixture()
def snipe_requests(tmp_path, monkeypatch):
    """An app with a real client class whose calls are recorded, not sent."""
    calls = []

    class RecordingSnipe(SettingsSnipeStub):
        def __init__(self, base_url, token, custom_field, **_options):
            super().__init__()
            self.connection = (base_url, token)

        def test_connection(self):
            calls.append(("connection", *self.connection))

        def list_status_labels(self):
            calls.append(("list", *self.connection))
            return super().list_status_labels()

        def get_status_label_exact(self, name):
            calls.append(("status", name))
            if name not in {"Deployed", "Ready to Deploy", "Wydane"}:
                raise SnipeError(f"Brak statusu „{name}” w Snipe-IT.")
            return {"id": 1, "name": name}

    monkeypatch.setattr("server.app.SnipeClient", RecordingSnipe)
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "ADMIN_USERNAME": "root",
            "ADMIN_PASSWORD": "correct-horse-battery-staple",
            "DATABASE_PATH": str(tmp_path / "bridge.db"),
            "LOGO_PATH": str(tmp_path / "logo"),
            "SNIPEIT_BASE_URL": "https://saved.example.org",
            "SNIPEIT_API_TOKEN": "saved-token",
            "SNIPEIT_STATUS_SERVICE": "Pending",
            "APP_LANGUAGE": "en",
            "DATABASE_BACKUP_INTERVAL_HOURS": 0,
            "SESSION_COOKIE_SECURE": False,
        }
    )
    web = application.test_client()
    admin_login(web)
    return application, web, calls


def check_settings(web, action, **fields):
    token = csrf(web.get("/admin/settings").get_data(as_text=True))
    return web.post(
        f"/admin/settings/{action}",
        data={"csrf_token": token, **fields},
        headers={"X-Requested-With": "fetch"},
    )


def test_connection_test_uses_the_values_in_the_form(snipe_requests):
    application, web, calls = snipe_requests
    masked = re.search(
        r'name="snipeit_api_token" value="([^"]+)"',
        web.get("/admin/settings").get_data(as_text=True),
    ).group(1)
    form = {
        "snipeit_base_url": "https://new.example.org/",
        "snipeit_api_token": "new-token",
        "snipeit_status_checkout": "Wydane",
        "snipeit_status_ready": "Ready to Deploy",
        "snipeit_status_service": "Ready to Deploy",
    }
    calls.clear()
    body = check_settings(web, "test-connection", **form).json
    assert body["ok"] is True
    assert "These settings are not saved yet." in body["message"]
    assert ("connection", "https://new.example.org", "new-token") in calls
    assert ("status", "Wydane") in calls and ("status", "Pending") not in calls

    # The mask means the stored token. Nothing in the test is saved.
    calls.clear()
    form["snipeit_api_token"] = masked
    form["snipeit_base_url"] = "https://saved.example.org/snipe"
    check_settings(web, "test-connection", **form)
    assert ("connection", "https://saved.example.org/snipe", "saved-token") in calls
    assert application.config["SNIPEIT_BASE_URL"] == "https://saved.example.org"
    assert application.config["SNIPEIT_STATUS_CHECKOUT"] == "Deployed"
    assert "saved-token" not in check_settings(web, "test-connection", **form).text


def test_connection_test_names_every_wrong_status_untranslated(snipe_requests):
    _application, web, _calls = snipe_requests
    form = {
        "snipeit_base_url": "https://saved.example.org",
        "snipeit_status_checkout": "Deployed",
        "snipeit_status_ready": "Status",
        "snipeit_status_service": "Pending",
    }
    for language, start in (("en", "Missing status"), ("pl", "Brak statusu")):
        web.get(f"/language/{language}?next=/")
        body = check_settings(web, "test-connection", **form).json
        assert body["ok"] is False
        assert f"{start} „Status”" in body["message"]
        assert f"{start} „Pending”" in body["message"]


def test_status_refresh_asks_the_server_in_the_form(snipe_requests):
    _application, web, calls = snipe_requests
    calls.clear()
    body = check_settings(
        web,
        "refresh-statuses",
        snipeit_base_url="https://new.example.org",
        snipeit_api_token="new-token",
    ).json
    assert ("list", "https://new.example.org", "new-token") in calls
    assert {"name": "Wydane", "type": "deployable"} in body["statuses"]


def test_connection_test_is_for_administrators(client):
    assert client.post("/admin/settings/test-connection").status_code in {302, 400}
    assert client.post("/operator/test").status_code in {400, 404}


def test_script_attributes_survive_translation(client):
    admin_login(client)
    for language, word in (("en", "unavailable"), ("pl", "niedostępny")):
        client.get(f"/language/{language}?next=/admin/settings")
        page = client.get("/admin/settings").get_data(as_text=True)
        assert page.count(f'data-status-select data-gone="{word}"') == 3


def test_terminal_styles_use_only_what_windows_ce_understands(client):
    static = Path(__file__).parents[1] / "server" / "static"
    styles = [(static / name).read_text("utf-8") for name in ("terminal.css", "terminal_safe.css")]
    for path in ("/terminal", "/terminal/diagnostics"):
        page = client.get(path, follow_redirects=True).get_data(as_text=True)
        styles += re.findall(r"<style.*?</style>", page, re.S)
        assert "fonts.css" not in page and "operator.css" not in page
    modern = re.compile(
        r"var\(|calc\(|rgba?\(|hsl|url\(|@media|@font-face|@supports|flex|grid|"
        r"\b(?:rem|vw|vh)\b|box-shadow|border-radius|transform|transition|::|:has|:not",
    )
    for style in styles:
        assert not modern.search(re.sub(r"/\*.*?\*/", "", style, flags=re.S))


@pytest.mark.parametrize(
    ("header", "text"), [("#202124", "#ffffff"), ("#F5F6F7", "#151515")]
)
def test_terminal_header_text_contrasts_with_the_configured_color(
    client, app, header, text
):
    app.config["HEADER_COLOR"] = header
    for safe_mode, selector in ((False, "header-table"), (True, "safe-header")):
        app.config["TERMINAL_SAFE_MODE"] = safe_mode
        page = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
        rule = re.search(rf"\.{selector} {{[^}}]*}}", page).group(0)
        assert f"color: {text}; background-color: {header};" in rule


def test_terminal_list_starts_with_the_newest_asset_and_the_confirmation(app):
    store = app.extensions["store"]
    for safe_mode in (False, True):
        app.config["TERMINAL_SAFE_MODE"] = safe_mode
        for language, confirm in (("en", "CONFIRM LIST (2 ITEMS)"), ("pl", "ZATWIERDŹ LISTĘ (2 SZT.)")):
            web = app.test_client()
            terminal = store.create_terminal()
            terminal_id = terminal["terminal_id"]
            store.pair_terminal_setup(terminal["pair_code"], "Operator", 1, "", language)
            store.reconfigure_terminal_checkout(
                terminal_id, 7, "Recipient", "r@example.org", "Operator", batch_mode=True
            )
            for number in (1, 2):
                store.add_batch_item(
                    terminal_id, {"asset": {"id": number, "asset_tag": f"TAG-{number}"}}
                )
            web.set_cookie(
                "stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"]
            )
            page = web.get(f"/terminal?t={terminal_id}").get_data(as_text=True)
            assert page.index(confirm) < page.index("TAG-2") < page.index("TAG-1")


def test_terminal_result_headline_is_localized(app):
    store = app.extensions["store"]
    for language, headline in (("en", "Checked out"), ("pl", "Przypisano")):
        web = app.test_client()
        terminal = store.create_terminal()
        terminal_id = terminal["terminal_id"]
        store.pair_terminal_setup(terminal["pair_code"], "Operator", 1, "", language)
        store.reconfigure_terminal_checkout(terminal_id, 7, "Recipient", "", "Operator")
        web.set_cookie(
            "stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"]
        )
        query = {"t": terminal_id, "result": "success", "msg": "Przypisano Dell 5440."}
        page = web.get("/terminal", query_string=query).get_data(as_text=True)
        assert f"<b>{headline}</b><span>Dell 5440." in page


def test_diagnostics_open_from_the_short_address(app):
    store = app.extensions["store"]
    # A browser without any session gets one instead of the pairing screen.
    fresh = app.test_client()
    page = fresh.get("/terminal/diagnostics", follow_redirects=True)
    assert "TERMINAL DIAGNOSTICS" in page.get_data(as_text=True)

    # A working terminal keeps its session, and the page links back to it.
    web = app.test_client()
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    store.pair_terminal_setup(terminal["pair_code"], "Operator", 1, "", "pl")
    cookie = "stb_terminal_" + terminal_id.replace("-", "")
    web.set_cookie(cookie, terminal["_access_token"])
    response = web.get("/terminal/diagnostics")
    assert response.headers["Location"] == f"/terminal/diagnostics?t={terminal_id}"
    assert store.get_terminal(terminal_id)["is_paired"]

    # Knowing an identifier is not enough.
    stranger = app.test_client()
    stranger.set_cookie(cookie, "wrong")
    location = stranger.get("/terminal/diagnostics").headers["Location"]
    assert terminal_id not in location


def test_diagnostics_measure_the_real_confirmation_layout(app):
    web = app.test_client()
    page = web.get("/terminal/diagnostics", follow_redirects=True)
    body = page.get_data(as_text=True)
    assert "terminal.css" in body and "SAMPLE SCREEN" in body
    # The sample must keep using the classes of the screen it stands for.
    terminal = (Path(__file__).parents[1] / "server/templates/terminal.html").read_text("utf-8")
    for name in ("who", "block", "asset-table", "two-buttons", "button half confirm", "scan-input scan-wide"):
        assert f'class="{name}"' in body and f'class="{name}"' in terminal
    web.post(page.request.full_path, data={"layout": "H28 W58", "avail": "320 x 320"})
    event = app.extensions["store"].recent_logs(1)[0]
    assert event["action"] == "diagnostic"
    assert "layout=H28 W58" in event["message"]


def test_terminal_header_says_whose_assets_are_processed(app):
    store = app.extensions["store"]
    for language, single, batch in (
        ("en", "Checkout for:", "Batch checkout for:"),
        ("pl", "Wydanie dla:", "Masowe wydanie dla:"),
    ):
        for batch_mode, title in ((False, single), (True, batch)):
            web = app.test_client()
            terminal = store.create_terminal()
            terminal_id = terminal["terminal_id"]
            store.pair_terminal_setup(terminal["pair_code"], "Operator", 1, "", language)
            store.reconfigure_terminal_checkout(
                terminal_id, 7, "Alex Morgan", "", "Operator", batch_mode=batch_mode
            )
            web.set_cookie(
                "stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"]
            )
            for safe_mode in (False, True):
                app.config["TERMINAL_SAFE_MODE"] = safe_mode
                page = web.get(f"/terminal?t={terminal_id}").get_data(as_text=True)
                assert page.index(f"<b>{title}</b>") < page.index("<b>Alex Morgan</b>")


def test_seamless_loading_is_optional_and_never_resends_a_form(client, app):
    assert app.config["TERMINAL_SEAMLESS_LOADING"] is True
    app.config["TERMINAL_SEAMLESS_LOADING"] = False
    ordinary = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    assert "requestScreen" not in ordinary and "form.submit();" in ordinary
    assert "window.location.replace(reloadUrl)" in ordinary

    app.config["TERMINAL_SEAMLESS_LOADING"] = True
    page = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    assert page.index("<!--screen-start-->") < page.index('id="pair-code"')
    assert page.index('id="pair-code"') < page.index("<!--screen-end-->")
    # Texts used by the script are replaced with the screen, in its language.
    for name in ("terminal-loading", "terminal-no-answer"):
        assert page.index("<!--screen-start-->") < page.index(f'id="{name}"')
        assert page.index(f'id="{name}"') < page.index("<!--screen-end-->")
    assert page.index("<!--screen-end-->") < page.index("<script")
    # Every recovery path opens the page with GET instead of repeating the form.
    assert "form.submit()" not in page
    recovery = page[page.index("function openTerminalPage") :]
    recovery = recovery[: recovery.index("function stopStatusPoll")]
    assert "var address = '/terminal?t=" in recovery
    assert "window.location.replace(address);" in recovery

    script = page[page.index("<script") : page.index("</script>")]
    # IE 6 has two connections: a form may not wait behind background requests.
    assert "/terminal/touch" not in page
    sending = script[script.index("function requestScreen") :]
    assert sending.index("stopStatusPoll();") < sending.index("request.send(")
    assert not re.search(r"=>|\b(?:let|const|class)\s|`|\.forEach|fetch\(|FormData", script)

    app.config["TERMINAL_SAFE_MODE"] = True
    safe = client.get("/terminal", follow_redirects=True).get_data(as_text=True)
    assert "<script" not in safe


def test_terminal_follows_the_language_of_the_operator_panel(client, app):
    store = app.extensions["store"]
    admin_login(client)
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    body = client.get("/").get_data(as_text=True)
    client.post(
        "/operator/pair-code",
        data={"csrf_token": csrf(body), "pair_code": terminal["pair_code"]},
    )
    start_return(client, terminal_id, body, "a" * 32)
    before = store.get_terminal(terminal_id)
    handheld = app.test_client()
    handheld.set_cookie(
        "stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"]
    )

    def screen():
        page = handheld.get(f"/terminal?t={terminal_id}").get_data(as_text=True)
        status = handheld.get(f"/terminal/status?t={terminal_id}").text
        # A page that does not match its own status would reload forever.
        assert f'terminalStatusSignature = "{status}"' in page
        return page, status

    english, english_status = screen()
    assert "SCAN RETURNED ASSET" in english
    client.get("/language/pl?next=/")
    polish, polish_status = screen()
    assert "ZESKANUJ ZWRACANY SPRZĘT" in polish
    assert polish_status != english_status

    # Saving the settings changes the language as well.
    form = client.get("/admin/settings").get_data(as_text=True)
    client.post(
        "/admin/settings",
        data={
            "csrf_token": csrf(form),
            "app_language": "en",
            "snipeit_base_url": "https://snipe.example.org",
            "primary_color": "#FFCD05",
            "header_color": "#202124",
        },
    )
    assert "SCAN RETURNED ASSET" in screen()[0]

    # The language is not work on the terminal, so undo is still possible.
    assert store.get_terminal(terminal_id)["updated_at"] == before["updated_at"]
    assert client.get("/operator/active-terminal/status").json["undo_seconds"] > 0


def test_language_does_not_reach_a_terminal_of_another_operator(client, app):
    store = app.extensions["store"]
    terminal_id, _body = paired_operator(client, app)
    other = app.test_client()
    admin_login(other)
    other.get("/language/pl?next=/")
    assert store.get_terminal(terminal_id)["language"] == "en"


def test_status_request_can_carry_the_activity_signal(app):
    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    store.pair_terminal_setup(terminal["pair_code"], "Operator", 1, "", "en")
    with store._connect() as connection:
        connection.execute("UPDATE terminals SET last_activity_at = last_activity_at - 300")
    web = app.test_client()
    web.set_cookie("stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"])
    idle = store.get_terminal(terminal_id)
    plain = web.get(f"/terminal/status?t={terminal_id}").text
    assert store.get_terminal(terminal_id)["last_activity_at"] == idle["last_activity_at"]
    assert web.get(f"/terminal/status?t={terminal_id}&used=1").text == plain
    assert store.get_terminal(terminal_id)["last_activity_at"] > idle["last_activity_at"]


def test_failed_batch_items_stay_on_the_list_with_their_reason(snipe_requests):
    application, _web, _calls = snipe_requests
    store = application.extensions["store"]
    snipe = application.extensions["snipe"]
    broken = {2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12}

    def resolve(scan_value):
        asset_id = int(scan_value)
        return Resolution("matched", [{"id": asset_id, "asset_tag": f"TAG-{asset_id}"}], {})

    def block_reason(asset):
        return "Status sprzętu nie pozwala na wydanie. " * 4 if asset["id"] in broken else None

    snipe.resolve_asset = resolve
    snipe.checkout_block_reason = block_reason
    snipe.checkout_asset = lambda *_args: {}

    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    store.pair_terminal_setup(terminal["pair_code"], "Operator", 1, "", "en")
    store.reconfigure_terminal_checkout(
        terminal_id, 7, "Recipient", "", "Operator", batch_mode=True
    )
    for number in range(1, 13):
        store.add_batch_item(
            terminal_id,
            {
                "asset": {
                    "id": number,
                    "asset_tag": f"TAG-{number}",
                    "_bridge_operation": "checkout",
                    "_bridge_status_id": 1,
                },
                "scan_value": str(number),
                "target_user_id": 7,
            },
        )
    handheld = application.test_client()
    handheld.set_cookie(
        "stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"]
    )
    response = handheld.post(f"/terminal/confirm-batch?t={terminal_id}")
    assert len(response.headers["Location"]) < 2000
    page = handheld.get(response.headers["Location"]).get_data(as_text=True)
    assert "Done: 1/12. The failed items are still on the list." in page
    assert "TAG-1<" not in page and page.count("<em>The asset status does not allow") == 11

    # The rest succeeds once the cause is gone, and the list is empty again.
    broken.clear()
    response = handheld.post(f"/terminal/confirm-batch?t={terminal_id}")
    assert "result=success" in response.headers["Location"]
    assert "count=11" in response.headers["Location"]
    assert store.get_batch_items(terminal_id) == []


def test_long_terminal_messages_fit_an_address(client, app):
    store = app.extensions["store"]
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    store.pair_terminal_setup(terminal["pair_code"], "Operator", 1, "", "pl")
    store.reconfigure_terminal_return(terminal_id, "ready", "Operator")
    client.set_cookie(
        "stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"]
    )

    def fail(_value):
        raise SnipeError("ąę" * 2000)

    app.extensions["snipe"].resolve_asset = fail
    response = client.post(f"/terminal/scan?t={terminal_id}", data={"code": "A"})
    assert len(response.headers["Location"]) < 2000


def test_operator_menu_changes_the_language_and_returns(client):
    admin_login(client)
    page = client.get("/operator/logs?per_page=50").get_data(as_text=True)
    link = re.search(r'data-language href="([^"]+language/pl[^"]*)"', page).group(1)
    response = client.get(link.replace("&amp;", "&"))
    assert response.headers["Location"] == "/operator/logs?per_page=50"
    polish = client.get(response.headers["Location"]).get_data(as_text=True)
    assert "Historia operacji" in polish and 'aria-label="Język interfejsu"' in polish


def test_repeated_terminal_form_runs_once_and_gets_the_same_answer(client, app):
    store = app.extensions["store"]
    snipe = app.extensions["snipe"]
    checked_out = []
    snipe.checkout_asset = lambda asset_id, *_args: checked_out.append(asset_id)
    terminal = store.create_terminal()
    terminal_id = terminal["terminal_id"]
    store.pair_terminal_setup(terminal["pair_code"], "Operator", 1, "", "en")
    store.reconfigure_terminal_checkout(terminal_id, 7, "Recipient", "", "Operator")
    client.set_cookie(
        "stb_terminal_" + terminal_id.replace("-", ""), terminal["_access_token"]
    )

    def send(action, key, attempt, **fields):
        return client.post(
            f"/terminal/{action}?t={terminal_id}",
            data={"idempotency_key": key, "attempt": str(attempt), **fields},
        ).headers["Location"]

    send("scan", "a" * 32, 1, code="A")
    first = send("confirm", "b" * 32, 1)
    assert "result=success" in first and checked_out == [64]
    # Without the key this would answer that there is nothing to confirm.
    assert send("confirm", "b" * 32, 2) == first
    assert checked_out == [64]

    # A copy that arrives first is carried out, whatever its number.
    send("scan", "c" * 32, 3, code="A")
    assert store.get_pending(terminal_id)
    assert "result=success" in send("confirm", "d" * 32, 2)
    assert checked_out == [64, 64]


def test_container_does_not_keep_idle_connections():
    dockerfile = (Path(__file__).parents[1] / "Dockerfile").read_text("utf-8")
    assert '"--keep-alive", "0"' in dockerfile


def test_former_operator_cannot_control_a_terminal_taken_over_by_another(client, app):
    store = app.extensions["store"]
    terminal_id, body = paired_operator(client, app)
    client.get("/language/pl?next=/")

    # The handheld ends the session and another operator pairs it.
    store.clear_target(terminal_id)
    code = store.get_terminal(terminal_id)["pair_code"]
    store.pair_terminal_setup(code, "Other Operator", 99, "other@example.org", "en")
    store.reconfigure_terminal_checkout(
        terminal_id, 7, "Right Recipient", "", "Other Operator", 99, "other@example.org"
    )
    before = store.get_terminal(terminal_id)

    start_return(client, terminal_id, body, "a" * 32)
    client.get("/language/pl?next=/")
    panel = client.get("/").get_data(as_text=True)
    assert "Right Recipient" not in panel
    assert store.get_terminal(terminal_id) == before


@pytest.mark.parametrize("target", ["//evil.example", "/\\evil.example", "/\t/evil.example"])
def test_language_redirect_stays_in_the_application(client, target):
    response = client.get("/language/pl", query_string={"next": target})
    assert response.headers["Location"] == "/login"


def test_data_cannot_use_the_markers_of_the_translator():
    page = '<option value="a">\ue000P1\ue001</option><option value="secret">b</option>'
    assert localize_html(page, "en").count("secret") == 1


@pytest.mark.parametrize(
    "address",
    [
        "https://new.example.org",
        "http://saved.example.org",
        "https://saved.example.org:8443",
        "https://saved.example.org@new.example.org",
        "https://new.example.org\\@saved.example.org",
        "https://saved.example.org.example.net",
        "https://saved.example.org:port",
    ],
)
def test_saved_token_is_never_sent_to_another_server(snipe_requests, address):
    application, web, calls = snipe_requests
    page = web.get("/admin/settings").get_data(as_text=True)
    masked = re.search(r'name="snipeit_api_token" value="([^"]+)"', page).group(1)
    calls.clear()
    for token in (masked, ""):
        for action in ("test-connection", "refresh-statuses"):
            body = check_settings(
                web, action, snipeit_base_url=address, snipeit_api_token=token
            ).json
            assert body["ok"] is False
            assert "Enter the API token again" in body["message"]
        form = {
            "csrf_token": csrf(page),
            "app_language": "en",
            "snipeit_base_url": address,
            "snipeit_api_token": token,
            "primary_color": "#FFCD05",
            "header_color": "#202124",
        }
        saved = web.post("/admin/settings", data=form).get_data(as_text=True)
        assert "Enter the API token again" in saved and "saved-token" not in saved
        assert application.config["SNIPEIT_BASE_URL"] == "https://saved.example.org"
    assert not [call for call in calls if call[1] == address]

    web.get("/language/pl?next=/")
    body = check_settings(web, "test-connection", snipeit_base_url=address).json
    assert "Wpisz ponownie token API" in body["message"]


def test_new_server_is_saved_with_a_typed_token(snipe_requests):
    application, web, _calls = snipe_requests
    page = web.get("/admin/settings").get_data(as_text=True)
    form = {
        "csrf_token": csrf(page),
        "app_language": "en",
        "snipeit_base_url": "https://new.example.org",
        "snipeit_api_token": "new-token",
        "primary_color": "#FFCD05",
        "header_color": "#202124",
    }
    assert web.post("/admin/settings", data=form).status_code == 302
    assert application.config["SNIPEIT_BASE_URL"] == "https://new.example.org"
    assert application.config["SNIPEIT_API_TOKEN"] == "new-token"
