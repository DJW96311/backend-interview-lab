"""Compress the finite resources used by the app shell."""

from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send


class HomeCompression:
    paths = frozenset(
        {
            "/",
            "/index.html",
            "/paper.css",
            "/styles.css",
            "/tutor-chat.css",
            "/client.js",
            "/reader.js",
            "/tutor-chat.js",
            "/api/state",
            "/atlas.js",
            "/atlas.css",
            "/lesson-visuals.js",
            "/lesson-labs-extra.js",
            "/lesson-visuals.css",
            "/api/atlas",
        }
    )

    def __init__(self, app: ASGIApp):
        self.app = app
        self.compressed = GZipMiddleware(app, minimum_size=1024, compresslevel=5)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        use_gzip = (
            scope["type"] == "http"
            and scope["method"] == "GET"
            and scope["path"] in self.paths
        )
        app = self.compressed if use_gzip else self.app
        await app(scope, receive, send)
