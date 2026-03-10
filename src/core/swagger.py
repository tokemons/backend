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

        /* ── WebSocket Panel ── */
        #ws-panel {{
            max-width: 1460px;
            margin: 20px auto 0;
            padding: 0 20px;
            font-family: "Inter", sans-serif;
        }}
        #ws-panel-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 12px 20px;
            background: #1C2533;
            border: 1px solid #2D3B4E;
            border-radius: 8px;
            cursor: pointer;
            transition: background 0.15s;
        }}
        #ws-panel-header:hover {{ background: #243044; }}
        #ws-panel-header h3 {{
            margin: 0;
            font-size: 16px;
            font-weight: 600;
            color: #E1E4E8;
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .ws-badge {{
            background: #0098EA;
            color: #fff;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 500;
        }}
        .ws-chevron {{
            transition: transform 0.2s;
            fill: #8B95A5;
        }}
        #ws-panel.ws-panel-open .ws-chevron {{
            transform: rotate(90deg);
        }}
        #ws-panel-body {{
            display: none;
            background: #1C2533;
            border: 1px solid #2D3B4E;
            border-top: none;
            border-radius: 0 0 8px 8px;
            overflow: hidden;
        }}
        #ws-panel.ws-panel-open #ws-panel-header {{
            border-radius: 8px 8px 0 0;
        }}
        #ws-panel.ws-panel-open #ws-panel-body {{
            display: block;
        }}
        .ws-section {{
            padding: 16px 20px;
            border-bottom: 1px solid #2D3B4E;
        }}
        .ws-section:last-child {{ border-bottom: none; }}
        .ws-section h4 {{
            margin: 0 0 12px;
            font-size: 14px;
            font-weight: 600;
            color: #E1E4E8;
        }}
        .ws-section p {{
            margin: 4px 0;
            font-size: 13px;
            color: #8B95A5;
        }}
        .ws-section code {{
            background: #182230;
            padding: 2px 6px;
            border-radius: 4px;
            font-size: 12px;
            color: #58A6FF;
            font-family: "SF Mono", "Fira Code", monospace;
        }}
        .ws-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }}
        .ws-table th {{
            text-align: left;
            padding: 8px 12px;
            color: #8B95A5;
            border-bottom: 1px solid #2D3B4E;
            font-weight: 500;
        }}
        .ws-table td {{
            padding: 8px 12px;
            color: #E1E4E8;
            border-bottom: 1px solid #2D3B4E;
        }}
        .ws-table td code {{
            background: #182230;
            padding: 2px 6px;
            border-radius: 4px;
            font-size: 12px;
            color: #58A6FF;
            font-family: "SF Mono", "Fira Code", monospace;
        }}
        .ws-msg-group-header {{
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 8px 0;
            cursor: pointer;
            font-size: 13px;
            font-weight: 600;
            color: #8B95A5;
        }}
        .ws-msg-group-header:hover {{ color: #E1E4E8; }}
        .ws-msg-group-body {{ display: none; }}
        .ws-msg-group.open .ws-msg-group-body {{ display: block; }}
        .ws-msg-group .ws-chevron-sm {{
            transition: transform 0.2s;
            fill: #8B95A5;
        }}
        .ws-msg-group.open .ws-chevron-sm {{ transform: rotate(90deg); }}
        .ws-msg-type {{
            margin: 4px 0;
            border: 1px solid #2D3B4E;
            border-radius: 6px;
            overflow: hidden;
        }}
        .ws-msg-type-header {{
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 8px 12px;
            cursor: pointer;
            background: #182230;
            transition: background 0.15s;
        }}
        .ws-msg-type-header:hover {{ background: #1a2a3d; }}
        .ws-msg-type-badge {{
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 600;
            color: #fff;
            flex-shrink: 0;
        }}
        .ws-msg-type-badge.send {{ background: #0098EA; }}
        .ws-msg-type-badge.recv {{ background: #1a9a5c; }}
        .ws-msg-type-name {{
            font-size: 13px;
            font-weight: 500;
            color: #E1E4E8;
            font-family: "SF Mono", "Fira Code", monospace;
        }}
        .ws-msg-type-desc {{
            font-size: 12px;
            color: #8B95A5;
            margin-left: auto;
        }}
        .ws-msg-type-body {{
            display: none;
            padding: 12px;
            background: #141B24;
            border-top: 1px solid #2D3B4E;
        }}
        .ws-msg-type.open .ws-msg-type-body {{ display: block; }}
        .ws-msg-type-body pre {{
            margin: 0;
            font-size: 12px;
            color: #E1E4E8;
            font-family: "SF Mono", "Fira Code", monospace;
            white-space: pre-wrap;
            word-break: break-word;
        }}
        .ws-client-header {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 12px;
        }}
        .ws-status-dot {{
            width: 10px;
            height: 10px;
            border-radius: 50%;
            background: #6b7280;
            flex-shrink: 0;
        }}
        .ws-status-dot.connecting {{ background: #e6a23c; }}
        .ws-status-dot.open {{ background: #2ecc71; box-shadow: 0 0 6px rgba(46,204,113,0.6); }}
        .ws-status-text {{
            font-size: 13px;
            color: #8B95A5;
        }}
        .ws-connect-btn {{
            margin-left: auto;
            padding: 6px 16px;
            border: none;
            border-radius: 6px;
            font-size: 13px;
            font-weight: 600;
            color: #fff;
            background: #0098EA;
            cursor: pointer;
            transition: background 0.15s;
        }}
        .ws-connect-btn:hover {{ background: #007bbd; }}
        .ws-connect-btn.connected {{ background: #c0392b; }}
        .ws-connect-btn.connected:hover {{ background: #a93226; }}
        .ws-input-area {{
            display: flex;
            flex-direction: column;
            gap: 8px;
            margin-bottom: 12px;
        }}
        .ws-input-row {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .ws-input-row select {{
            flex: 1;
            padding: 6px 10px;
            background: #182230;
            border: 1px solid #2D3B4E;
            border-radius: 6px;
            color: #E1E4E8;
            font-size: 13px;
        }}
        .ws-input-row select option {{ background: #1C2533; }}
        #ws-message-input {{
            width: 100%;
            min-height: 100px;
            padding: 10px 12px;
            background: #182230;
            border: 1px solid #2D3B4E;
            border-radius: 6px;
            color: #E1E4E8;
            font-family: "SF Mono", "Fira Code", monospace;
            font-size: 12px;
            resize: vertical;
            outline: none;
        }}
        #ws-message-input:focus {{ border-color: #0098EA; }}
        .ws-input-actions {{
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .ws-input-actions label {{
            font-size: 12px;
            color: #8B95A5;
            display: flex;
            align-items: center;
            gap: 4px;
            cursor: pointer;
        }}
        .ws-send-btn {{
            margin-left: auto;
            padding: 6px 20px;
            border: none;
            border-radius: 6px;
            font-size: 13px;
            font-weight: 600;
            color: #fff;
            background: #0098EA;
            cursor: pointer;
            transition: background 0.15s;
        }}
        .ws-send-btn:hover {{ background: #007bbd; }}
        .ws-send-btn:disabled {{ background: #2D3B4E; cursor: not-allowed; }}
        .ws-log {{
            max-height: 400px;
            overflow-y: auto;
            background: #141B24;
            border: 1px solid #2D3B4E;
            border-radius: 6px;
            padding: 8px;
            margin-bottom: 8px;
        }}
        .ws-log-entry {{
            padding: 6px 10px;
            margin: 2px 0;
            border-left: 3px solid #2D3B4E;
            font-size: 12px;
            font-family: "SF Mono", "Fira Code", monospace;
            word-break: break-all;
        }}
        .ws-log-entry .ws-log-time {{ color: #5C6878; margin-right: 6px; }}
        .ws-log-entry .ws-log-arrow {{ margin-right: 6px; font-weight: 700; }}
        .ws-log-entry.sent {{ border-left-color: #0098EA; }}
        .ws-log-entry.sent .ws-log-arrow {{ color: #0098EA; }}
        .ws-log-entry.received {{ border-left-color: #1a9a5c; }}
        .ws-log-entry.received .ws-log-arrow {{ color: #1a9a5c; }}
        .ws-log-entry.error {{ border-left-color: #c0392b; color: #e74c3c; }}
        .ws-log-entry.error .ws-log-arrow {{ color: #c0392b; }}
        .ws-log-entry.system {{ border-left-color: #6b7280; color: #8B95A5; }}
        .ws-log-entry .ws-log-text {{ color: #E1E4E8; }}
        .ws-log-entry.error .ws-log-text {{ color: #e74c3c; }}
        .ws-log-entry.system .ws-log-text {{ color: #8B95A5; }}
        .ws-clear-btn {{
            padding: 4px 12px;
            border: 1px solid #2D3B4E;
            border-radius: 4px;
            background: transparent;
            color: #8B95A5;
            font-size: 12px;
            cursor: pointer;
            transition: all 0.15s;
        }}
        .ws-clear-btn:hover {{ background: #2D3B4E; color: #E1E4E8; }}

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
            ws: null,                // WebSocket instance
            wsStatus: "closed",      // "closed" | "connecting" | "open"
        }};
        let syncGeneration = 0;

        // --- WS Message Type Catalog ---
        var WS_MESSAGE_TYPES = {{
            clientToServer: [
                {{
                    type: "battle.action",
                    description: "Submit a battle action (attack, switch, use item)",
                    payloadSchema: "action: string (required)\\nmove_id: UUID (optional)\\nmove_power: int (optional)\\nmove_type: string (optional)\\nmove_category: string (optional)",
                    example: {{ type: "battle.action", payload: {{ action: "attack", move_id: "00000000-0000-0000-0000-000000000001" }}, request_id: "optional-uuid" }}
                }},
                {{
                    type: "battle.forfeit",
                    description: "Forfeit the current battle",
                    payloadSchema: "(empty)",
                    example: {{ type: "battle.forfeit", payload: {{}}, request_id: "optional-uuid" }}
                }},
                {{
                    type: "battle.run",
                    description: "Attempt to run from a wild battle",
                    payloadSchema: "(empty)",
                    example: {{ type: "battle.run", payload: {{}}, request_id: "optional-uuid" }}
                }}
            ],
            serverToClient: [
                {{ type: "battle.waiting", description: "Waiting for opponent action", payloadSchema: "message: string" }},
                {{ type: "battle.turn_result", description: "Turn resolved with events", payloadSchema: "turn_number: int\\nevents: Event[]\\nbattle_ended: bool\\nwinner_character_id: UUID | null" }},
                {{ type: "battle.end", description: "Battle finished", payloadSchema: "winner_character_id: UUID | null" }},
                {{ type: "battle.opponent_ready", description: "Opponent submitted their action", payloadSchema: "(empty)" }},
                {{ type: "battle.opponent_forfeit", description: "Opponent forfeited the battle", payloadSchema: "battle_id: UUID\\nstatus: string\\nwinner_character_id: UUID | null" }},
                {{ type: "battle.escape_result", description: "Run attempt result", payloadSchema: "success: bool\\nescape_chance: float" }},
                {{ type: "battle.forfeit_result", description: "Your forfeit result", payloadSchema: "battle_id: UUID\\nstatus: string\\nwinner_character_id: UUID | null" }},
                {{ type: "error", description: "Error response", payloadSchema: "code: string\\ndetail: string" }}
            ]
        }};

        var WS_CLOSE_CODES = [
            {{ code: 4001, meaning: "Authentication failed (missing/invalid token)" }},
            {{ code: 4003, meaning: "User is banned" }},
            {{ code: 4004, meaning: "Character not found" }},
            {{ code: 4008, meaning: "Connection timeout (idle)" }},
            {{ code: 4009, meaning: "Duplicate connection (same character)" }}
        ];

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
                injectWsPanel();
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
        // --- WebSocket Panel ---
        function escapeHtml(text) {{
            return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
        }}

        function clearWsLog() {{
            var log = document.getElementById("ws-log");
            if (log) log.innerHTML = "";
        }}

        function addWsLogEntry(kind, text) {{
            var log = document.getElementById("ws-log");
            if (!log) return;
            var now = new Date();
            var ts = String(now.getHours()).padStart(2, "0") + ":" +
                     String(now.getMinutes()).padStart(2, "0") + ":" +
                     String(now.getSeconds()).padStart(2, "0") + "." +
                     String(now.getMilliseconds()).padStart(3, "0");
            var arrow = kind === "sent" ? "\u2191" : kind === "received" ? "\u2193" : kind === "error" ? "\u2717" : "\u2022";
            var entry = document.createElement("div");
            entry.className = "ws-log-entry " + kind;
            entry.innerHTML = '<span class="ws-log-time">' + ts + '</span>' +
                              '<span class="ws-log-arrow">' + arrow + '</span>' +
                              '<span class="ws-log-text">' + escapeHtml(text) + '</span>';
            log.appendChild(entry);
            log.scrollTop = log.scrollHeight;
        }}

        function renderWsStatus() {{
            var dot = document.querySelector(".ws-status-dot");
            var text = document.querySelector(".ws-status-text");
            var connectBtn = document.querySelector(".ws-connect-btn");
            var sendBtn = document.querySelector(".ws-send-btn");
            if (!dot || !text || !connectBtn) return;

            dot.className = "ws-status-dot";
            if (state.wsStatus === "connecting") {{
                dot.classList.add("connecting");
                text.textContent = "Connecting...";
                connectBtn.textContent = "Cancel";
                connectBtn.classList.add("connected");
            }} else if (state.wsStatus === "open") {{
                dot.classList.add("open");
                text.textContent = "Connected";
                connectBtn.textContent = "Disconnect";
                connectBtn.classList.add("connected");
            }} else {{
                text.textContent = "Disconnected";
                connectBtn.textContent = "Connect";
                connectBtn.classList.remove("connected");
            }}
            if (sendBtn) sendBtn.disabled = state.wsStatus !== "open";
        }}

        function handleWsConnect() {{
            if (state.wsStatus === "open" || state.wsStatus === "connecting") {{
                if (state.ws) state.ws.close();
                return;
            }}
            var token = localStorage.getItem("swagger_jwt");
            if (!token) {{
                addWsLogEntry("error", "No JWT token set. Use the JWT button to set a token first.");
                return;
            }}
            var protocol = location.protocol === "https:" ? "wss:" : "ws:";
            var url = protocol + "//" + location.host + "/v1/ws/game?token=" + encodeURIComponent(token);
            addWsLogEntry("system", "Connecting to " + url.split("?")[0] + "...");
            state.wsStatus = "connecting";
            renderWsStatus();

            var ws = new WebSocket(url);
            state.ws = ws;

            ws.onopen = function() {{
                state.wsStatus = "open";
                renderWsStatus();
                addWsLogEntry("system", "Connected");
            }};
            ws.onmessage = function(event) {{
                var text = event.data;
                try {{
                    var parsed = JSON.parse(text);
                    text = JSON.stringify(parsed, null, 2);
                    if (parsed.error) {{
                        addWsLogEntry("error", text);
                    }} else {{
                        addWsLogEntry("received", text);
                    }}
                }} catch (e) {{
                    addWsLogEntry("received", text);
                }}
            }};
            ws.onclose = function(event) {{
                state.wsStatus = "closed";
                state.ws = null;
                renderWsStatus();
                var reason = event.reason ? " (" + event.reason + ")" : "";
                addWsLogEntry("system", "Disconnected: code " + event.code + reason);
            }};
            ws.onerror = function() {{
                addWsLogEntry("error", "WebSocket error");
            }};
        }}

        function handleWsSend() {{
            if (state.wsStatus !== "open" || !state.ws) {{
                addWsLogEntry("error", "Not connected");
                return;
            }}
            var ta = document.getElementById("ws-message-input");
            if (!ta || !ta.value.trim()) return;
            var msg;
            try {{
                msg = JSON.parse(ta.value);
            }} catch (e) {{
                addWsLogEntry("error", "Invalid JSON: " + e.message);
                return;
            }}
            var autoRid = document.getElementById("ws-auto-rid");
            if (autoRid && autoRid.checked && !msg.request_id) {{
                msg.request_id = (typeof crypto.randomUUID === "function")
                    ? crypto.randomUUID()
                    : Array.from(crypto.getRandomValues(new Uint8Array(16)),
                        function(b) {{ return b.toString(16).padStart(2, "0"); }}).join("");
            }}
            var json = JSON.stringify(msg);
            state.ws.send(json);
            addWsLogEntry("sent", JSON.stringify(msg, null, 2));
        }}

        function handleWsTypeSelect() {{
            var sel = document.getElementById("ws-type-select");
            var ta = document.getElementById("ws-message-input");
            if (!sel || !ta) return;
            var selectedType = sel.value;
            if (!selectedType) return;
            for (var i = 0; i < WS_MESSAGE_TYPES.clientToServer.length; i++) {{
                var mt = WS_MESSAGE_TYPES.clientToServer[i];
                if (mt.type === selectedType) {{
                    ta.value = JSON.stringify(mt.example, null, 2);
                    return;
                }}
            }}
        }}

        function injectWsPanel() {{
            if (document.getElementById("ws-panel")) return;

            var ccRows = "";
            for (var i = 0; i < WS_CLOSE_CODES.length; i++) {{
                var cc = WS_CLOSE_CODES[i];
                ccRows += "<tr><td><code>" + cc.code + "</code></td><td>" + cc.meaning + "</td></tr>";
            }}

            var c2sHtml = "";
            for (var i = 0; i < WS_MESSAGE_TYPES.clientToServer.length; i++) {{
                var mt = WS_MESSAGE_TYPES.clientToServer[i];
                c2sHtml += '<div class="ws-msg-type">' +
                    '<div class="ws-msg-type-header">' +
                    '<span class="ws-msg-type-badge send">SEND</span>' +
                    '<span class="ws-msg-type-name">' + mt.type + '</span>' +
                    '<span class="ws-msg-type-desc">' + mt.description + '</span>' +
                    '</div>' +
                    '<div class="ws-msg-type-body"><pre>' + mt.payloadSchema +
                    "\\n\\nExample:\\n" + JSON.stringify(mt.example, null, 2) + '</pre></div>' +
                    '</div>';
            }}

            var s2cHtml = "";
            for (var i = 0; i < WS_MESSAGE_TYPES.serverToClient.length; i++) {{
                var mt = WS_MESSAGE_TYPES.serverToClient[i];
                s2cHtml += '<div class="ws-msg-type">' +
                    '<div class="ws-msg-type-header">' +
                    '<span class="ws-msg-type-badge recv">RECV</span>' +
                    '<span class="ws-msg-type-name">' + mt.type + '</span>' +
                    '<span class="ws-msg-type-desc">' + mt.description + '</span>' +
                    '</div>' +
                    '<div class="ws-msg-type-body"><pre>' + mt.payloadSchema + '</pre></div>' +
                    '</div>';
            }}

            var typeOpts = '<option value="">-- select message type --</option>';
            for (var i = 0; i < WS_MESSAGE_TYPES.clientToServer.length; i++) {{
                typeOpts += '<option value="' + WS_MESSAGE_TYPES.clientToServer[i].type + '">' +
                    WS_MESSAGE_TYPES.clientToServer[i].type + '</option>';
            }}

            var panel = document.createElement("div");
            panel.id = "ws-panel";
            panel.innerHTML =
                '<div id="ws-panel-header">' +
                    '<h3>WebSocket API <span class="ws-badge">ws://</span></h3>' +
                    '<svg class="ws-chevron" width="16" height="16" viewBox="0 0 24 24"><path d="M10 6L8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z"/></svg>' +
                '</div>' +
                '<div id="ws-panel-body">' +
                    '<div class="ws-section">' +
                        '<h4>Connection</h4>' +
                        '<p>Endpoint: <code>ws(s)://' + location.host + '/v1/ws/game?token=JWT</code></p>' +
                        '<p>Authentication: JWT access token via <code>token</code> query parameter</p>' +
                        '<p>Protocol: JSON envelope &#123;"type", "payload", "request_id"&#125;</p>' +
                    '</div>' +
                    '<div class="ws-section">' +
                        '<h4>Close Codes</h4>' +
                        '<table class="ws-table"><thead><tr><th>Code</th><th>Meaning</th></tr></thead>' +
                        '<tbody>' + ccRows + '</tbody></table>' +
                    '</div>' +
                    '<div class="ws-section">' +
                        '<h4>Message Types</h4>' +
                        '<div class="ws-msg-group open" id="ws-c2s-group">' +
                            '<div class="ws-msg-group-header">' +
                                '<svg class="ws-chevron-sm" width="12" height="12" viewBox="0 0 24 24"><path d="M10 6L8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z"/></svg>' +
                                ' Client \u2192 Server' +
                            '</div>' +
                            '<div class="ws-msg-group-body">' + c2sHtml + '</div>' +
                        '</div>' +
                        '<div class="ws-msg-group open" id="ws-s2c-group">' +
                            '<div class="ws-msg-group-header">' +
                                '<svg class="ws-chevron-sm" width="12" height="12" viewBox="0 0 24 24"><path d="M10 6L8.59 7.41 13.17 12l-4.58 4.59L10 18l6-6z"/></svg>' +
                                ' Server \u2192 Client' +
                            '</div>' +
                            '<div class="ws-msg-group-body">' + s2cHtml + '</div>' +
                        '</div>' +
                    '</div>' +
                    '<div class="ws-section">' +
                        '<h4>Interactive Client</h4>' +
                        '<div class="ws-client-header">' +
                            '<span class="ws-status-dot"></span>' +
                            '<span class="ws-status-text">Disconnected</span>' +
                            '<button class="ws-connect-btn" type="button">Connect</button>' +
                        '</div>' +
                        '<div class="ws-input-area">' +
                            '<div class="ws-input-row">' +
                                '<select id="ws-type-select">' + typeOpts + '</select>' +
                            '</div>' +
                            '<textarea id="ws-message-input" placeholder="Enter JSON message..."></textarea>' +
                            '<div class="ws-input-actions">' +
                                '<label><input type="checkbox" id="ws-auto-rid" checked> Auto request_id</label>' +
                                '<button class="ws-send-btn" type="button" disabled>Send</button>' +
                            '</div>' +
                        '</div>' +
                        '<div id="ws-log" class="ws-log"></div>' +
                        '<button class="ws-clear-btn" type="button">Clear Log</button>' +
                    '</div>' +
                '</div>';

            var topbar = document.querySelector(".topbar");
            if (topbar && topbar.parentNode) {{
                topbar.parentNode.insertBefore(panel, topbar.nextSibling);
            }} else {{
                document.body.appendChild(panel);
            }}

            document.getElementById("ws-panel-header").addEventListener("click", function() {{
                panel.classList.toggle("ws-panel-open");
            }});

            var msgHeaders = panel.querySelectorAll(".ws-msg-type-header");
            for (var i = 0; i < msgHeaders.length; i++) {{
                msgHeaders[i].addEventListener("click", function() {{
                    this.parentNode.classList.toggle("open");
                }});
            }}

            var groupHeaders = panel.querySelectorAll(".ws-msg-group-header");
            for (var i = 0; i < groupHeaders.length; i++) {{
                groupHeaders[i].addEventListener("click", function() {{
                    this.parentNode.classList.toggle("open");
                }});
            }}

            panel.querySelector(".ws-connect-btn").addEventListener("click", handleWsConnect);
            panel.querySelector(".ws-send-btn").addEventListener("click", handleWsSend);
            document.getElementById("ws-type-select").addEventListener("change", handleWsTypeSelect);
            panel.querySelector(".ws-clear-btn").addEventListener("click", clearWsLog);

            document.getElementById("ws-message-input").addEventListener("keydown", function(e) {{
                if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {{
                    e.preventDefault();
                    handleWsSend();
                }}
            }});
        }}

    }})();
    </script>
</body>
</html>
"""
    return HTMLResponse(content=content, media_type="text/html")
