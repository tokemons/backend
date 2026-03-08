"""Custom Swagger UI with TON Wallet Connect button for dev authentication."""

import html

from fastapi.responses import HTMLResponse

SWAGGER_UI_VERSION = "5.18.2"
TONCONNECT_UI_VERSION = "2.4.2"

LOGO_URL = "https://raw.githubusercontent.com/tokemons/assets/refs/heads/master/tokemons-logo-dark.svg"


def get_custom_swagger_ui_html(
    *,
    openapi_url: str,
    title: str,
    tonconnect_manifest_url: str,
    telegram_oauth_enabled: bool = False,
) -> HTMLResponse:
    """Return custom Swagger UI HTML with embedded TonConnect wallet button."""
    title = html.escape(title)
    openapi_url = html.escape(openapi_url)
    tonconnect_manifest_url = html.escape(tonconnect_manifest_url)

    content = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="theme-color" content="#141B24">
    <title>{title}</title>
    <link rel="icon" type="image/svg+xml" href="{LOGO_URL}">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@{SWAGGER_UI_VERSION}/swagger-ui.css">
    <style>
        html {{ box-sizing: border-box; overflow-y: scroll; }}
        *, *::before, *::after {{ box-sizing: inherit; }}
        body {{ margin: 0; background: #141B24; color: #E1E4E8; }}

        .swagger-ui {{ font-family: "Inter", sans-serif; }}

        /* ── Topbar ── */
        .topbar {{ background-color: #1B2A3D; }}
        .topbar-wrapper {{
            display: flex;
            align-items: center;
            justify-content: space-between;
        }}
        .topbar-wrapper a {{
            flex: 0 0 auto;
            max-width: none;
            display: flex;
            align-items: center;
            text-decoration: none;
        }}

        /* Скрыть поле поиска + Explore */
        .topbar .download-url-wrapper {{ display: none !important; }}

        /* ── Hide duplicate Authorize button & scheme container ── */
        .swagger-ui .auth-wrapper {{ display: none !important; }}
        .swagger-ui .scheme-container {{ display: none !important; }}

        /* ── Hide entire info section (title is in topbar) ── */
        .swagger-ui .info {{ display: none !important; }}

        /* ── Shared topbar button base ── */
        .topbar-btn {{
            color: #fff;
            border: none;
            border-radius: 10px;
            padding: 8px 20px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            white-space: nowrap;
            transition: all 0.2s;
        }}
        .topbar-btn:hover {{
            transform: translateY(-1px);
        }}
        .topbar-btn::before {{
            content: "";
            display: inline-block;
            width: 8px; height: 8px;
            border-radius: 50%;
            background: #6b7280;
            margin-right: 8px;
            vertical-align: middle;
        }}
        .topbar-btn.connected::before {{
            background: #2ecc71;
            box-shadow: 0 0 6px rgba(46,204,113,0.6);
        }}
        .topbar-btn.connected {{
            background: #2ecc71;
        }}

        /* ── TON Connect button ── */
        #ton-connect-btn {{
            background: #0098EA;
            box-shadow: 0 0 12px rgba(0,152,234,0.3);
        }}
        #ton-connect-btn:hover {{
            box-shadow: 0 0 20px rgba(0,152,234,0.5);
        }}
        #ton-connect-btn.connected:hover {{
            background: #e74c3c;
        }}

        /* ── Telegram Login button ── */
        #telegram-login-btn {{
            background: #2AABEE;
            box-shadow: 0 0 12px rgba(42,171,238,0.3);
        }}
        #telegram-login-btn:hover {{
            box-shadow: 0 0 20px rgba(42,171,238,0.5);
        }}

        /* ── JWT button ── */
        #jwt-btn {{
            background: #6b7280;
        }}
        #jwt-btn:hover {{
            background: #4b5563;
        }}
        #jwt-btn.connected {{
            background: #2ecc71;
        }}
        #jwt-btn.connected:hover {{
            background: #27ae60;
        }}

        /* ── Logout button ── */
        #logout-btn {{
            background: #6b7280;
            padding: 6px 14px;
            font-size: 13px;
        }}
        #logout-btn:hover {{
            background: #e74c3c;
        }}
        #logout-btn::before {{
            display: none;
        }}

        /* ── Topbar buttons container ── */
        #topbar-buttons {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}

        /* ── HTTP method colors ── */
        .swagger-ui .opblock.opblock-get {{ background: rgba(0,152,234,0.08); border-color: #0098EA; }}
        .swagger-ui .opblock.opblock-get .opblock-summary-method {{ background: #0098EA; }}
        .swagger-ui .opblock.opblock-post {{ background: rgba(26,154,92,0.08); border-color: #1a9a5c; }}
        .swagger-ui .opblock.opblock-post .opblock-summary-method {{ background: #1a9a5c; }}
        .swagger-ui .opblock.opblock-put {{ background: rgba(230,162,60,0.08); border-color: #e6a23c; }}
        .swagger-ui .opblock.opblock-put .opblock-summary-method {{ background: #e6a23c; }}
        .swagger-ui .opblock.opblock-delete {{ background: rgba(192,57,43,0.08); border-color: #c0392b; }}
        .swagger-ui .opblock.opblock-delete .opblock-summary-method {{ background: #c0392b; }}
        .swagger-ui .opblock.opblock-patch {{ background: rgba(142,68,173,0.08); border-color: #8e44ad; }}
        .swagger-ui .opblock.opblock-patch .opblock-summary-method {{ background: #8e44ad; }}

        /* ── Dark Theme ── */

        /* Global text */
        .swagger-ui,
        .swagger-ui .opblock-tag,
        .swagger-ui .opblock-tag small,
        .swagger-ui h1, .swagger-ui h2, .swagger-ui h3, .swagger-ui h4, .swagger-ui h5,
        .swagger-ui p, .swagger-ui label, .swagger-ui span,
        .swagger-ui .markdown p, .swagger-ui .markdown li,
        .swagger-ui .renderedMarkdown p,
        .swagger-ui table thead tr th,
        .swagger-ui table thead tr td,
        .swagger-ui .parameter__name,
        .swagger-ui .parameter__type,
        .swagger-ui .parameter__in,
        .swagger-ui .response-col_status,
        .swagger-ui .response-col_links,
        .swagger-ui .tab li,
        .swagger-ui .opblock .opblock-section-header h4,
        .swagger-ui .opblock .opblock-section-header label,
        .swagger-ui .model-title,
        .swagger-ui .model {{ color: #E1E4E8; }}

        .swagger-ui .opblock-description-wrapper p,
        .swagger-ui .opblock-external-docs-wrapper p,
        .swagger-ui .opblock-tag small,
        .swagger-ui table thead tr th,
        .swagger-ui .parameter__name.required span,
        .swagger-ui .parameter__name.required::after {{ color: #8B95A5; }}

        .swagger-ui a {{ color: #58A6FF; }}
        .swagger-ui a:hover {{ color: #79B8FF; }}
        .swagger-ui .opblock-tag:hover {{ background: #243044; }}

        /* Opblocks */
        .swagger-ui .opblock .opblock-summary {{ border-bottom: 1px solid #2D3B4E; }}
        .swagger-ui .opblock .opblock-section-header {{
            background: #1C2533;
            border-bottom: 1px solid #2D3B4E;
        }}
        .swagger-ui .opblock-body {{ background: #1C2533; }}
        .swagger-ui .opblock .opblock-summary-description {{ color: #8B95A5; }}
        .swagger-ui .opblock .opblock-summary-path,
        .swagger-ui .opblock .opblock-summary-path__deprecated {{ color: #E1E4E8; }}

        /* Parameters table */
        .swagger-ui table tbody tr td {{
            border-bottom: 1px solid #2D3B4E;
            color: #E1E4E8;
        }}
        .swagger-ui table tbody tr {{ background: transparent; }}
        .swagger-ui .parameters-col_description input[type=text],
        .swagger-ui .parameters-col_description textarea {{
            background: #182230;
            border: 1px solid #2D3B4E;
            color: #E1E4E8;
        }}
        .swagger-ui .parameters-col_description input[type=text]::placeholder,
        .swagger-ui .parameters-col_description textarea::placeholder {{ color: #5C6878; }}

        /* Models section */
        .swagger-ui section.models {{
            border: 1px solid #2D3B4E;
            background: #1C2533;
        }}
        .swagger-ui section.models .model-container {{
            background: #1C2533;
            border-bottom: 1px solid #2D3B4E;
        }}
        .swagger-ui section.models .model-container:hover {{ background: #243044; }}
        .swagger-ui section.models h4 {{ color: #E1E4E8; }}
        .swagger-ui .model-box {{ background: #1C2533; }}
        .swagger-ui section.models.is-open h4 {{ border-bottom: 1px solid #2D3B4E; }}
        .swagger-ui .prop-type {{ color: #58A6FF; }}
        .swagger-ui .prop-format {{ color: #8B95A5; }}

        /* Responses */
        .swagger-ui .responses-inner {{ background: #1C2533; }}
        .swagger-ui .responses-inner h4,
        .swagger-ui .responses-inner h5 {{ color: #E1E4E8; }}
        .swagger-ui .response-col_description__inner p {{ color: #8B95A5; }}
        .swagger-ui table.responses-table tbody tr td {{ border-bottom: 1px solid #2D3B4E; }}
        .swagger-ui .response-col_description .response-col_description__inner div.markdown p {{ color: #8B95A5; }}
        .swagger-ui table.headers tbody tr td {{ border-bottom: 1px solid #2D3B4E; }}
        .swagger-ui .responses-header td.col_header {{ color: #8B95A5; }}

        /* Inputs & selects */
        .swagger-ui select,
        .swagger-ui input[type=text],
        .swagger-ui input[type=password],
        .swagger-ui input[type=search],
        .swagger-ui input[type=email],
        .swagger-ui input[type=file],
        .swagger-ui textarea {{
            background: #182230;
            border: 1px solid #2D3B4E;
            color: #E1E4E8;
        }}
        .swagger-ui select {{ color: #E1E4E8; }}
        .swagger-ui select option {{ background: #1C2533; color: #E1E4E8; }}
        .swagger-ui input::placeholder,
        .swagger-ui textarea::placeholder {{ color: #5C6878; }}

        /* Buttons */
        .swagger-ui .btn {{
            background: #243044;
            color: #E1E4E8;
            border-color: #2D3B4E;
        }}
        .swagger-ui .btn:hover {{ background: #2D3B4E; }}
        .swagger-ui .btn.execute {{
            background: #0098EA;
            color: #fff;
            border-color: #0098EA;
        }}
        .swagger-ui .btn.execute:hover {{ background: #007bbd; }}
        .swagger-ui .btn.cancel {{
            background: transparent;
            color: #c0392b;
            border-color: #c0392b;
        }}
        .swagger-ui .btn.cancel:hover {{ background: rgba(192,57,43,0.1); }}
        .swagger-ui .copy-to-clipboard {{
            background: #243044;
            border: 1px solid #2D3B4E;
        }}
        .swagger-ui .copy-to-clipboard button {{ color: #8B95A5; }}

        /* Auth modal */
        .swagger-ui .dialog-ux .backdrop-ux {{ background: rgba(0,0,0,0.7); }}
        .swagger-ui .dialog-ux .modal-ux {{
            background: #1C2533;
            border: 1px solid #2D3B4E;
        }}
        .swagger-ui .dialog-ux .modal-ux-header {{
            border-bottom: 1px solid #2D3B4E;
        }}
        .swagger-ui .dialog-ux .modal-ux-header h3 {{ color: #E1E4E8; }}

        /* ── JWT Modal ── */
        #jwt-modal-backdrop {{
            display: none;
            position: fixed;
            inset: 0;
            z-index: 10000;
            background: rgba(0,0,0,0.6);
            align-items: center;
            justify-content: center;
        }}
        #jwt-modal-backdrop.open {{
            display: flex;
        }}
        #jwt-modal {{
            width: 520px;
            max-width: 90vw;
            background: #1C2533;
            border: 1px solid #2D3B4E;
            border-radius: 12px;
            box-shadow: 0 8px 32px rgba(0,0,0,0.4);
            overflow: hidden;
        }}
        #jwt-modal-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 16px 20px;
            border-bottom: 1px solid #2D3B4E;
        }}
        #jwt-modal-header h3 {{
            margin: 0;
            font-size: 16px;
            font-weight: 600;
            color: #E1E4E8;
        }}
        #jwt-modal-header .jwt-modal-close {{
            background: none;
            border: none;
            color: #8B95A5;
            font-size: 22px;
            cursor: pointer;
            padding: 0 4px;
            line-height: 1;
        }}
        #jwt-modal-header .jwt-modal-close:hover {{
            color: #E1E4E8;
        }}
        #jwt-modal-body {{
            padding: 20px;
        }}
        #jwt-modal-body label {{
            display: block;
            font-size: 13px;
            font-weight: 500;
            color: #8B95A5;
            margin-bottom: 8px;
        }}
        #jwt-token-input {{
            width: 100%;
            min-height: 80px;
            padding: 10px 12px;
            background: #182230;
            border: 1px solid #2D3B4E;
            border-radius: 8px;
            color: #E1E4E8;
            font-family: "SF Mono", "Fira Code", "Fira Mono", monospace;
            font-size: 13px;
            resize: vertical;
            outline: none;
        }}
        #jwt-token-input:focus {{
            border-color: #0098EA;
        }}
        #jwt-token-input::placeholder {{
            color: #5C6878;
        }}
        #jwt-modal-footer {{
            display: flex;
            justify-content: flex-end;
            gap: 10px;
            padding: 16px 20px;
            border-top: 1px solid #2D3B4E;
        }}
        #jwt-modal-footer button {{
            padding: 8px 20px;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            border: none;
            transition: background 0.15s;
        }}
        #jwt-modal-clear {{
            background: transparent;
            color: #c0392b;
            border: 1px solid #c0392b;
            margin-right: auto;
        }}
        #jwt-modal-clear:hover {{
            background: rgba(192,57,43,0.1);
        }}
        #jwt-modal-cancel {{
            background: #2D3B4E;
            color: #E1E4E8;
        }}
        #jwt-modal-cancel:hover {{
            background: #3D4F66;
        }}
        #jwt-modal-apply {{
            background: #0098EA;
            color: #fff;
        }}
        #jwt-modal-apply:hover {{
            background: #007bbd;
        }}

        /* Code blocks */
        .swagger-ui .microlight {{ background: #1A2332 !important; color: #E1E4E8 !important; }}
        .swagger-ui pre {{ background: #1A2332; color: #E1E4E8; }}
        .swagger-ui code {{ background: #1A2332; color: #E1E4E8; }}
        .swagger-ui .example pre {{ background: #1A2332; }}
        .swagger-ui .highlight-code {{ background: #1A2332; }}
        .swagger-ui .highlight-code .microlight {{ background: #1A2332 !important; }}

        /* Errors */
        .swagger-ui .errors-wrapper {{
            background: #1C2533;
            border: 1px solid #c0392b;
        }}
        .swagger-ui .errors-wrapper h4 {{ color: #c0392b; }}

        /* Scrollbars */
        .swagger-ui ::-webkit-scrollbar {{ width: 8px; height: 8px; }}
        .swagger-ui ::-webkit-scrollbar-track {{ background: #141B24; }}
        .swagger-ui ::-webkit-scrollbar-thumb {{ background: #2D3B4E; border-radius: 4px; }}
        .swagger-ui ::-webkit-scrollbar-thumb:hover {{ background: #3D4F66; }}
        .swagger-ui {{ scrollbar-color: #2D3B4E #141B24; }}

        /* SVG icons */
        .swagger-ui svg.arrow {{ fill: #8B95A5; }}
        .swagger-ui button svg {{ fill: #8B95A5; }}
        .swagger-ui .expand-operation svg {{ fill: #8B95A5; }}
        .swagger-ui .model-toggle::after {{ background: url("data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'%3E%3Cpath fill='%238B95A5' d='M10 6L8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z'/%3E%3C/svg%3E") center no-repeat; }}

        /* Misc */
        .swagger-ui .loading-container {{ background: #141B24; }}
        .swagger-ui .loading-container .loading::after {{ color: #8B95A5; }}
        .swagger-ui .tab li {{ color: #8B95A5; }}
        .swagger-ui .tab li.active {{ color: #E1E4E8; }}
        .swagger-ui .opblock-body .opblock-section .opblock-section-request-body {{ background: #1C2533; }}
        .swagger-ui .try-out__btn {{ color: #E1E4E8; border-color: #2D3B4E; }}
        .swagger-ui .try-out__btn:hover {{ background: #243044; }}
        .swagger-ui .servers > label {{ color: #8B95A5; }}
        .swagger-ui .servers > label select {{ background: #182230; border-color: #2D3B4E; color: #E1E4E8; }}
        .swagger-ui input[type=checkbox] {{ accent-color: #0098EA; }}
        .swagger-ui .wrapper {{ background: transparent; }}
        .swagger-ui .opblock-tag {{ border-bottom: 1px solid #2D3B4E; }}
        .swagger-ui section.models h4 span {{ color: #E1E4E8 !important; }}
    </style>
</head>
<body>
    <div id="swagger-ui"></div>

    <script src="https://unpkg.com/swagger-ui-dist@{SWAGGER_UI_VERSION}/swagger-ui-bundle.js"></script>
    <script src="https://unpkg.com/swagger-ui-dist@{SWAGGER_UI_VERSION}/swagger-ui-standalone-preset.js"></script>
    <script src="https://unpkg.com/@tonconnect/ui@{TONCONNECT_UI_VERSION}/dist/tonconnect-ui.min.js"></script>

    <!-- Pure utility functions for TON address conversion -->
    <script>
    function crc16(data) {{
        var poly = 0x1021, crc = 0;
        for (var i = 0; i < data.length; i++) {{
            crc ^= data[i] << 8;
            for (var j = 0; j < 8; j++) {{
                if (crc & 0x8000) {{
                    crc = (crc << 1) ^ poly;
                }} else {{
                    crc = crc << 1;
                }}
                crc &= 0xFFFF;
            }}
        }}
        return crc;
    }}

    function rawToFriendly(rawAddress) {{
        if (!rawAddress) return null;
        var parts = rawAddress.split(":");
        if (parts.length !== 2) return rawAddress;
        var workchain = parseInt(parts[0], 10);
        var hexHash = parts[1];
        if (hexHash.length !== 64) return rawAddress;

        var tag = new Uint8Array(34);
        tag[0] = 0x11;  // non-bounceable tag
        tag[1] = workchain & 0xFF;
        for (var i = 0; i < 32; i++) {{
            tag[2 + i] = parseInt(hexHash.substr(i * 2, 2), 16);
        }}

        var crc = crc16(tag);
        var full = new Uint8Array(36);
        full.set(tag);
        full[34] = (crc >> 8) & 0xFF;
        full[35] = crc & 0xFF;

        var binary = "";
        for (var i = 0; i < full.length; i++) {{
            binary += String.fromCharCode(full[i]);
        }}
        return btoa(binary).replace(/\\+/g, "-").replace(/\\//g, "_");
    }}
    </script>

    <script>
    (function() {{
        const MANIFEST_URL = "{tonconnect_manifest_url}";
        const LOGO_URL = "{LOGO_URL}";
        const TELEGRAM_OAUTH_ENABLED = {"true" if telegram_oauth_enabled else "false"};
        let tonConnectUI = null;
        let swaggerUI = null;

        // --- State ---
        let state = {{
            user: null,              // UserReadDTO from GET /me (or null)
            tonSdkConnected: false,  // TonConnect SDK session active
            tonSdkRawAddress: null,  // raw address from TonConnect SDK (0:hex format)
        }};
        let syncGeneration = 0;

        // --- Swagger UI ---
        swaggerUI = SwaggerUIBundle({{
            url: "{openapi_url}",
            dom_id: "#swagger-ui",
            presets: [
                SwaggerUIBundle.presets.apis,
                SwaggerUIStandalonePreset,
            ],
            layout: "StandaloneLayout",
            deepLinking: true,
            onComplete: function() {{
                injectTonConnectButton();
                initTonConnect();
                if (TELEGRAM_OAUTH_ENABLED) {{ injectTelegramButton(); }}
                injectJwtButton();
                injectJwtModal();
                injectLogoutButton();
                syncUserState();
            }},
        }});

        // --- State sync ---
        async function syncUserState() {{
            var gen = ++syncGeneration;
            try {{
                var resp = await fetch("/v1/auth/me");
                if (gen !== syncGeneration) return;  // stale
                if (resp.ok) {{
                    state.user = await resp.json();
                }} else if (resp.status === 401) {{
                    state.user = null;
                }}
                // 5xx / network error: keep state.user unchanged
            }} catch (e) {{
                if (gen !== syncGeneration) return;
                // network error: keep state.user unchanged
            }}
            renderTonButton();
            renderTelegramButton();
            renderJwtButton();
            renderLogoutButton();
        }}

        // --- Render helpers ---
        function applyButtonState(btnId, config) {{
            var btn = document.getElementById(btnId);
            if (!btn) return;
            btn.textContent = config.label;
            if (config.connected) {{
                btn.classList.add("connected");
            }} else {{
                btn.classList.remove("connected");
            }}
            if (config.hoverLabel) {{
                btn.onmouseenter = function() {{
                    btn.textContent = config.hoverLabel;
                    btn.style.background = "#e74c3c";
                }};
                btn.onmouseleave = function() {{
                    btn.textContent = config.label;
                    btn.style.background = "";
                }};
            }} else {{
                btn.onmouseenter = null;
                btn.onmouseleave = null;
                btn.style.background = "";
            }}
        }}

        function renderTonButton() {{
            var rawAddr = (state.user && state.user.wallet_addresses && state.user.wallet_addresses.length > 0)
                ? state.user.wallet_addresses[0]
                : state.tonSdkRawAddress;
            var friendly = rawToFriendly(rawAddr);
            var shortAddr = friendly ? "Wallet: " + friendly.slice(0, 6) + "\u2026" + friendly.slice(-4) : null;

            if (!state.user) {{
                // Not authenticated
                if (!state.tonSdkConnected) {{
                    applyButtonState("ton-connect-btn", {{ label: "Connect Wallet", connected: false }});
                }} else {{
                    applyButtonState("ton-connect-btn", {{ label: shortAddr || "Wallet Connected", connected: true, hoverLabel: "Disconnect Wallet" }});
                }}
            }} else if (state.user.public_key) {{
                // Authenticated with wallet linked
                applyButtonState("ton-connect-btn", {{
                    label: shortAddr || "Wallet Linked",
                    connected: true,
                    hoverLabel: state.tonSdkConnected ? "Disconnect Wallet" : null,
                }});
            }} else {{
                // Authenticated but no wallet linked
                if (!state.tonSdkConnected) {{
                    applyButtonState("ton-connect-btn", {{ label: "Link Wallet", connected: false }});
                }} else {{
                    applyButtonState("ton-connect-btn", {{ label: shortAddr || "Wallet Connected", connected: true, hoverLabel: "Disconnect Wallet" }});
                }}
            }}
        }}

        function renderTelegramButton() {{
            if (!TELEGRAM_OAUTH_ENABLED) return;
            if (!state.user) {{
                applyButtonState("telegram-login-btn", {{ label: "Sign in with Telegram", connected: false }});
            }} else if (state.user.telegram_id) {{
                var label = state.user.username
                    ? "TG: @" + state.user.username
                    : state.user.display_name
                        ? "TG: " + state.user.display_name
                        : "Telegram Connected";
                applyButtonState("telegram-login-btn", {{ label: label, connected: true }});
            }} else {{
                applyButtonState("telegram-login-btn", {{ label: "Link Telegram", connected: false }});
            }}
        }}

        function renderLogoutButton() {{
            var btn = document.getElementById("logout-btn");
            if (!btn) return;
            btn.style.display = state.user ? "" : "none";
        }}

        // --- Button injection ---
        function injectTonConnectButton() {{
            var topbar = document.querySelector(".topbar");
            if (!topbar) return;

            // Remove search bar + Explore
            var searchBar = topbar.querySelector(".download-url-wrapper");
            if (searchBar) searchBar.remove();

            // Replace Swagger logo with icon + text
            var logoLink = topbar.querySelector(".topbar-wrapper a");
            if (logoLink) {{
                logoLink.innerHTML =
                    '<img src="' + LOGO_URL + '" alt="Tokemons" height="28" style="border-radius:6px">'
                    + '<span style="color:#fff;font-family:Inter,sans-serif;font-size:18px;font-weight:700;margin-left:10px">'
                    + 'Tokemons API</span>'
                    + '<span style="background:rgba(255,255,255,0.15);color:#7ec8f0;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:500;margin-left:10px">'
                    + 'v2.0.0</span>';
            }}

            // Add Connect Wallet button into .topbar-wrapper (flex container)
            var topbarWrapper = topbar.querySelector(".topbar-wrapper");
            if (!topbarWrapper) topbarWrapper = topbar;

            var buttonsContainer = document.createElement("div");
            buttonsContainer.id = "topbar-buttons";
            topbarWrapper.appendChild(buttonsContainer);

            var btn = document.createElement("button");
            btn.id = "ton-connect-btn";
            btn.className = "topbar-btn";
            btn.textContent = "Connect Wallet";
            btn.onclick = handleTonButtonClick;
            buttonsContainer.appendChild(btn);
        }}

        function injectTelegramButton() {{
            var container = document.getElementById("topbar-buttons");
            if (!container) return;

            var btn = document.createElement("button");
            btn.id = "telegram-login-btn";
            btn.className = "topbar-btn";
            btn.textContent = "Sign in with Telegram";
            btn.onclick = handleTelegramButtonClick;

            // Insert before the TonConnect button
            var tonBtn = document.getElementById("ton-connect-btn");
            if (tonBtn) {{
                container.insertBefore(btn, tonBtn);
            }} else {{
                container.appendChild(btn);
            }}
        }}

        function injectLogoutButton() {{
            var container = document.getElementById("topbar-buttons");
            if (!container) return;

            var btn = document.createElement("button");
            btn.id = "logout-btn";
            btn.className = "topbar-btn";
            btn.textContent = "Logout";
            btn.style.display = "none";
            btn.onclick = handleLogout;
            container.appendChild(btn);
        }}

        // --- JWT manual entry ---
        function injectJwtButton() {{
            var container = document.getElementById("topbar-buttons");
            if (!container) return;
            var btn = document.createElement("button");
            btn.id = "jwt-btn";
            btn.className = "topbar-btn";
            btn.textContent = "JWT";
            btn.onclick = handleJwtButtonClick;
            container.insertBefore(btn, container.firstChild);
        }}

        function handleJwtButtonClick() {{
            openJwtModal();
        }}

        function injectJwtModal() {{
            if (document.getElementById("jwt-modal-backdrop")) return;
            var backdrop = document.createElement("div");
            backdrop.id = "jwt-modal-backdrop";
            backdrop.innerHTML =
                '<div id="jwt-modal">' +
                    '<div id="jwt-modal-header">' +
                        '<h3>Enter JWT Token</h3>' +
                        '<button class="jwt-modal-close" type="button">&times;</button>' +
                    '</div>' +
                    '<div id="jwt-modal-body">' +
                        '<label for="jwt-token-input">Paste your JWT access token below</label>' +
                        '<textarea id="jwt-token-input" placeholder="eyJhbGciOiJIUzI1NiIs..."></textarea>' +
                    '</div>' +
                    '<div id="jwt-modal-footer">' +
                        '<button id="jwt-modal-clear" type="button">Clear</button>' +
                        '<button id="jwt-modal-cancel" type="button">Cancel</button>' +
                        '<button id="jwt-modal-apply" type="button">Apply</button>' +
                    '</div>' +
                '</div>';
            document.body.appendChild(backdrop);

            backdrop.addEventListener("click", function(e) {{
                if (e.target === backdrop) closeJwtModal();
            }});
            backdrop.querySelector(".jwt-modal-close").addEventListener("click", closeJwtModal);
            document.getElementById("jwt-modal-clear").addEventListener("click", clearJwtToken);
            document.getElementById("jwt-modal-cancel").addEventListener("click", closeJwtModal);
            document.getElementById("jwt-modal-apply").addEventListener("click", submitJwtToken);
            document.addEventListener("keydown", function(e) {{
                if (e.key === "Escape" && backdrop.classList.contains("open")) {{
                    closeJwtModal();
                }}
            }});
        }}

        function openJwtModal() {{
            var backdrop = document.getElementById("jwt-modal-backdrop");
            if (!backdrop) return;
            var input = document.getElementById("jwt-token-input");
            if (input) input.value = localStorage.getItem("swagger_jwt") || "";
            backdrop.classList.add("open");
            if (input) input.focus();
        }}

        function closeJwtModal() {{
            var backdrop = document.getElementById("jwt-modal-backdrop");
            if (backdrop) backdrop.classList.remove("open");
        }}

        function clearJwtToken() {{
            localStorage.removeItem("swagger_jwt");
            clearSwaggerAuth();
            var input = document.getElementById("jwt-token-input");
            if (input) input.value = "";
            renderJwtButton();
            closeJwtModal();
            syncUserState();
        }}

        function submitJwtToken() {{
            var input = document.getElementById("jwt-token-input");
            var token = input ? input.value.trim() : "";
            if (token) {{
                localStorage.setItem("swagger_jwt", token);
                setSwaggerAuth(token);
                syncUserState();
            }}
            closeJwtModal();
        }}

        function renderJwtButton() {{
            var btn = document.getElementById("jwt-btn");
            if (!btn) return;
            var hasToken = !!localStorage.getItem("swagger_jwt");
            if (hasToken) {{
                btn.classList.add("connected");
                btn.textContent = "JWT \u2713";
            }} else {{
                btn.classList.remove("connected");
                btn.textContent = "JWT";
            }}
        }}

        // --- TonConnect ---
        function initTonConnect() {{
            if (typeof TonConnectUI === "undefined" && typeof TON_CONNECT_UI !== "undefined") {{
                window.TonConnectUI = TON_CONNECT_UI;
            }}

            var TonConnectUIClass =
                (typeof TonConnectUI !== "undefined" && TonConnectUI.TonConnectUI) ||
                (typeof TON_CONNECT_UI !== "undefined" && TON_CONNECT_UI.TonConnectUI) ||
                null;

            if (!TonConnectUIClass) {{
                console.error("[TonConnect] SDK not loaded");
                return;
            }}

            tonConnectUI = new TonConnectUIClass({{
                manifestUrl: MANIFEST_URL,
            }});

            var nonce = typeof crypto.randomUUID === "function"
                ? crypto.randomUUID()
                : Array.from(crypto.getRandomValues(new Uint8Array(16)),
                    function(b) {{ return b.toString(16).padStart(2, "0"); }}).join("");

            tonConnectUI.setConnectRequestParameters({{
                state: "ready",
                value: {{ tonProof: nonce }},
            }});

            tonConnectUI.onStatusChange(handleWalletStatusChange);
        }}

        function extractRawAddress(wallet) {{
            var workchain = wallet.account.chain === "-239" ? "0" : "-1";
            return workchain + ":" + wallet.account.address.slice(-64);
        }}

        function handleWalletStatusChange(wallet) {{
            if (wallet && wallet.connectItems && wallet.connectItems.tonProof) {{
                var proof = wallet.connectItems.tonProof.proof;
                state.tonSdkConnected = true;
                state.tonSdkRawAddress = extractRawAddress(wallet);
                renderTonButton();
                authenticateWithProof(wallet, proof);
            }} else if (wallet) {{
                // Auto-reconnect (no proof)
                state.tonSdkConnected = true;
                state.tonSdkRawAddress = extractRawAddress(wallet);
                renderTonButton();
            }} else {{
                // Disconnected
                state.tonSdkConnected = false;
                state.tonSdkRawAddress = null;
                renderTonButton();
            }}
        }}

        async function authenticateWithProof(wallet, proof) {{
            var address = extractRawAddress(wallet);
            var body = {{
                address: address,
                proof: {{
                    domain: proof.domain.value,
                    timestamp: proof.timestamp,
                    payload: proof.payload,
                    signature: proof.signature,
                    state_init: wallet.account.walletStateInit || null,
                }},
                public_key: wallet.account.publicKey || null,
            }};

            try {{
                var resp = await fetch("/v1/auth/ton-proof", {{
                    method: "POST",
                    headers: {{ "Content-Type": "application/json" }},
                    body: JSON.stringify(body),
                }});

                if (!resp.ok) {{
                    var err = await resp.json();
                    console.error("[TonConnect] Auth failed:", err);
                    alert("Auth failed: " + (err.detail || resp.statusText));
                    return;
                }}

                var data = await resp.json();
                setSwaggerAuth(data.access_token);
                await syncUserState();
            }} catch (e) {{
                console.error("[TonConnect] Auth error:", e);
                alert("Auth error: " + e.message);
            }}
        }}

        function setSwaggerAuth(token) {{
            if (swaggerUI) {{
                swaggerUI.preauthorizeApiKey("BearerAuth", token);
            }}
        }}

        function clearSwaggerAuth() {{
            if (swaggerUI) {{
                swaggerUI.getSystem().authActions.logout(["BearerAuth"]);
            }}
        }}

        async function handleTonButtonClick() {{
            if (!tonConnectUI) {{
                alert("TonConnect SDK not initialized");
                return;
            }}

            if (state.tonSdkConnected) {{
                await tonConnectUI.disconnect();
            }} else {{
                await tonConnectUI.openModal();
            }}
        }}

        // --- Telegram OAuth ---
        function handleTelegramButtonClick() {{
            // Display-only when connected — use Logout to sign out
            if (state.user && state.user.telegram_id) return;

            var w = 500, h = 600;
            var left = (screen.width - w) / 2;
            var top = (screen.height - h) / 2;
            window.open(
                "/v1/auth/telegram/login",
                "telegram_oauth",
                "width=" + w + ",height=" + h + ",left=" + left + ",top=" + top
            );
        }}

        window.addEventListener("message", function(event) {{
            if (event.origin !== window.location.origin) return;
            if (event.data && event.data.type === "telegram_oauth_success") {{
                setSwaggerAuth(event.data.access_token);
                syncUserState();
            }}
            if (event.data && event.data.type === "telegram_oauth_error") {{
                alert("Telegram auth failed: " + event.data.error);
            }}
        }});

        // --- Logout ---
        async function handleLogout() {{
            try {{
                await fetch("/v1/auth/logout", {{ method: "POST" }});
            }} catch (e) {{
                // session may already be expired
            }}
            if (state.tonSdkConnected && tonConnectUI) {{
                try {{
                    await tonConnectUI.disconnect();
                }} catch (e) {{
                    // ignore SDK errors
                }}
            }}
            clearSwaggerAuth();
            localStorage.removeItem("swagger_jwt");
            state.user = null;
            state.tonSdkConnected = false;
            state.tonSdkRawAddress = null;
            renderTonButton();
            renderTelegramButton();
            renderJwtButton();
            renderLogoutButton();
        }}
    }})();
    </script>
</body>
</html>
"""
    return HTMLResponse(content=content, media_type="text/html")
