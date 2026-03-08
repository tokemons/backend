"""Custom Swagger UI with TON Wallet Connect button for dev authentication."""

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
    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="theme-color" content="#1B2A3D">
    <title>{title}</title>
    <link rel="icon" type="image/svg+xml" href="{LOGO_URL}">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@{SWAGGER_UI_VERSION}/swagger-ui.css">
    <style>
        html {{ box-sizing: border-box; overflow-y: scroll; }}
        *, *::before, *::after {{ box-sizing: inherit; }}
        body {{ margin: 0; background: linear-gradient(180deg, #f0f2f7 0%, #fafafa 120px); background-attachment: fixed; }}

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
        .swagger-ui .opblock.opblock-get {{ background: rgba(0,152,234,0.05); border-color: #0098EA; }}
        .swagger-ui .opblock.opblock-get .opblock-summary-method {{ background: #0098EA; }}
        .swagger-ui .opblock.opblock-post .opblock-summary-method {{ background: #1a9a5c; }}
        .swagger-ui .opblock.opblock-put .opblock-summary-method {{ background: #e6a23c; }}
        .swagger-ui .opblock.opblock-delete .opblock-summary-method {{ background: #c0392b; }}
        .swagger-ui .opblock.opblock-patch .opblock-summary-method {{ background: #8e44ad; }}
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
            state.user = null;
            state.tonSdkConnected = false;
            state.tonSdkRawAddress = null;
            renderTonButton();
            renderTelegramButton();
            renderLogoutButton();
        }}
    }})();
    </script>
</body>
</html>
"""
    return HTMLResponse(content=html, media_type="text/html")
