"""API docs pages served entirely from our own domain.

FastAPI's default /docs and /redoc load scripts, styles and Google Fonts from
third-party servers, which exposes every visitor's IP address to them (GDPR).
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

# Kept out of /static, which is replaced by the uploads volume in production.
ASSETS_DIR = Path(__file__).parent / "docs_assets"
ASSETS_URL = "/docs-assets"


def register_docs(app: FastAPI) -> None:
    """Add self-hosted /docs and /redoc; the app must set docs_url and redoc_url to None."""
    app.mount(ASSETS_URL, StaticFiles(directory=ASSETS_DIR), name="docs-assets")

    @app.get("/docs", include_in_schema=False)
    def swagger_docs() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url=app.openapi_url,
            title=f"{app.title} - Swagger UI",
            swagger_js_url=f"{ASSETS_URL}/swagger-ui-bundle.js",
            swagger_css_url=f"{ASSETS_URL}/swagger-ui.css",
            swagger_favicon_url=f"{ASSETS_URL}/favicon.png",
            # Swagger otherwise calls validator.swagger.io on public hosts.
            swagger_ui_parameters={"validatorUrl": None},
        )

    @app.get("/redoc", include_in_schema=False)
    def redoc_docs() -> HTMLResponse:
        page = get_redoc_html(
            openapi_url=app.openapi_url,
            title=f"{app.title} - ReDoc",
            redoc_js_url=f"{ASSETS_URL}/redoc.standalone.js",
            redoc_favicon_url=f"{ASSETS_URL}/favicon.png",
            with_google_fonts=False,
        )
        fonts = f'<link href="{ASSETS_URL}/fonts.css" rel="stylesheet">'
        return HTMLResponse(page.body.decode().replace("</head>", f"{fonts}</head>", 1))
