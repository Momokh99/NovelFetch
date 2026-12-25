import urllib.parse

from bs4 import BeautifulSoup

from sources.novelphoenix import NovelPhoenixSource


class NovelFireSource(NovelPhoenixSource):
    """NovelFire compatibility source backed by its successor novelphoenix.com.

    NovelFire moved to Novel Phoenix with the same slugs and catalog layout;
    novelfire.net now answers Cloudflare 522 from every region.  Keeping this
    source name lets existing ``novelfire:`` library entries keep resolving,
    while all requests (including old saved ``/book/...`` URLs) go to the
    working site.
    """

    BASE_URL = "https://novelphoenix.com"

    @property
    def name(self) -> str:
        return "novelfire"

    @property
    def label(self) -> str:
        return "NovelFire"

    @property
    def ascii_art(self) -> str:
        return """
    ███╗   ██╗ ██████╗ ██╗   ██╗███████╗██╗       ███████╗██╗██████╗ ███████╗
    ████╗  ██║██╔═══██╗██║   ██║██╔════╝██║       ██╔════╝██║██╔══██╗██╔════╝
    ██╔██╗ ██║██║   ██║██║   ██║█████╗  ██║       █████╗  ██║██████╔╝█████╗
    ██║╚██╗██║██║   ██║╚██╗ ██╔╝██╔══╝  ██║       ██╔══╝  ██║██╔══██╗██╔══╝
    ██║ ╚████║╚██████╔╝ ╚████╔╝ ███████╗███████╗  ██║     ██║██║  ██║███████╗
    ╚═╝  ╚═══╝ ╚═════╝   ╚═══╝  ╚══════╝╚══════╝  ╚═╝     ╚═╝╚═╝  ╚═╝╚══════╝"""

    @property
    def browse_urls(self) -> dict[str, str]:
        return {
            "home": "https://novelphoenix.com/",
            "latest": "https://novelphoenix.com/genre-all/sort-new/status-all/all-novel",
            "popular": "https://novelphoenix.com/genre-all/sort-popular/status-all/all-novel",
            "newest": "https://novelphoenix.com/genre-all/sort-latest-release/status-all/all-novel",
            "completed": "https://novelphoenix.com/genre-all/sort-popular/status-completed/all-novel",
            "ongoing": "https://novelphoenix.com/genre-all/sort-popular/status-ongoing/all-novel",
            "chinese": "https://novelphoenix.com/genre-all/sort-popular/status-all/chinese-novel",
            "japanese": "https://novelphoenix.com/genre-all/sort-popular/status-all/japanese-novel",
            "english": "https://novelphoenix.com/genre-all/sort-popular/status-all/english-novel",
        }

    @staticmethod
    def _mirror_url(url: str) -> str:
        """Rewrite an old novelfire.net URL onto Novel Phoenix's URL scheme."""
        parsed = urllib.parse.urlsplit(url)
        host = (parsed.hostname or "").removeprefix("www.")
        if host != "novelfire.net":
            return url
        path = parsed.path
        if path in ("", "/", "/home"):
            path = "/"
        elif path.startswith("/book/"):
            path = "/novel/" + path[len("/book/") :]
        return urllib.parse.urlunsplit(
            ("https", "novelphoenix.com", path, parsed.query, parsed.fragment)
        )

    def _absolutize(self, url: str) -> str:
        return self._mirror_url(super()._absolutize(url))

    def parse_slug(self, url: str) -> str | None:
        return super().parse_slug(self._mirror_url(url))

    def qualify_slug(self, slug: str) -> str:
        return f"novelfire:{slug}"

    async def fetch_url(self, url: str, params: dict | None = None) -> BeautifulSoup:
        return await super().fetch_url(self._mirror_url(url), params=params)
