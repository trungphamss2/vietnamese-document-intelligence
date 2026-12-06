"""Static files of the web UI, served so that browsers always check for a newer version."""

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


class NoCacheStaticFiles(StaticFiles):
    """StaticFiles that marks every response `Cache-Control: no-cache`.

    Without a Cache-Control header the browser picks its own lifetime from Last-Modified (heuristic
    caching) and may reuse an old style.css for hours after the UI changed, next to a new index.html.
    `no-cache` still lets the browser keep the files, but it must revalidate them on each use
    (If-None-Match -> 304 Not Modified when unchanged), so a changed file is seen at the next page load.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response
