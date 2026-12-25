import urllib.parse

from bs4 import BeautifulSoup

from core.http_client import fetch_text, get_client_with_headers, parse_html
from sources.base import Source

_MAX_SEARCH_PAGES = 50  # ScribbleHub gives no total-page count in HTML


class ScribbleHubSource(Source):
    BASE_URL = "https://www.scribblehub.com"

    def __init__(self):
        self._headers = {"Referer": "https://www.scribblehub.com/"}
        # Reused across calls so the httpx fallback keeps one pooled/keep-alive
        # connection instead of paying a fresh TCP+TLS handshake per request.
        self._client = get_client_with_headers(self._headers)

    @property
    def name(self) -> str:
        return "scribblehub"

    @property
    def label(self) -> str:
        return "ScribbleHub"

    @property
    def ascii_art(self) -> str:
        return """\
███████╗ ██████╗██████╗ ██╗██████╗ ██████╗ ██╗     ███████╗██╗  ██╗██╗   ██╗██████╗
██╔════╝██╔════╝██╔══██╗██║██╔══██╗██╔══██╗██║     ██╔════╝██║  ██║██║   ██║██╔══██╗
███████╗██║     ██████╔╝██║██████╔╝██████╔╝██║     █████╗  ███████║██║   ██║██████╔╝
╚════██║██║     ██╔══██╗██║██╔══██╗██╔══██╗██║     ██╔══╝  ██╔══██║██║   ██║██╔══██╗
███████║╚██████╗██║  ██║██║██████╔╝██████╔╝███████╗███████╗██║  ██║╚██████╔╝██████╔╝
╚══════╝ ╚═════╝╚═╝  ╚═╝╚═╝╚═════╝ ╚═════╝ ╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚═════╝"""

    @property
    def browse_urls(self) -> dict[str, str]:
        return {
            "hot": "https://www.scribblehub.com/series-ranking/",
            "latest": "https://www.scribblehub.com/latest-series/",
            "popular": "https://www.scribblehub.com/series-finder/?sf=1&sort=pageviews&order=desc",
            "completed": "https://www.scribblehub.com/series-finder/?sf=1&cp=completed",
        }

    @property
    def genres(self) -> dict[str, str]:
        return {
            "action": "Action",
            "adventure": "Adventure",
            "comedy": "Comedy",
            "drama": "Drama",
            "ecchi": "Ecchi",
            "fanfiction": "Fanfiction",
            "fantasy": "Fantasy",
            "harem": "Harem",
            "historical": "Historical",
            "horror": "Horror",
            "isekai": "Isekai",
            "josei": "Josei",
            "litrpg": "LitRPG",
            "martial-arts": "Martial Arts",
            "mecha": "Mecha",
            "mystery": "Mystery",
            "psychological": "Psychological",
            "romance": "Romance",
            "school-life": "School Life",
            "sci-fi": "Sci-fi",
            "seinen": "Seinen",
            "slice-of-life": "Slice of Life",
            "sports": "Sports",
            "supernatural": "Supernatural",
            "tragedy": "Tragedy",
        }

    async def fetch_url(
        self,
        url: str,
        params: dict | None = None,
        *,
        headers: dict[str, str] | None = None,
    ) -> BeautifulSoup:
        merged_headers = {**self._headers, **(headers or {})}
        result = await fetch_text(
            self._client,
            url,
            params=params,
            headers=merged_headers,
        )
        if result.blocked:
            self._blocked = True
        return await parse_html(result.text)

    def parse_slug(self, url: str) -> str | None:
        o = urllib.parse.urlparse(url)
        if o.hostname and "scribblehub.com" in o.hostname:
            parts = o.path.split("/")
            if "series" in parts:
                idx = parts.index("series")
                slug = "/".join(parts[idx + 1 :]).rstrip("/")
                return slug
        return None

    def qualify_slug(self, slug: str) -> str:
        return f"scribblehub:{slug}"

    def extract_novel_rows(self, soup) -> list[dict]:
        results = []
        rows = soup.select(".search_main_box")
        for row in rows:
            title_tag = row.select_one(".search_title a")
            if not title_tag:
                continue
            href = title_tag.get("href", "")
            slug = self.parse_slug(href)
            img_tag = row.select_one(".search_img img")
            cover = img_tag.get("src", "") if img_tag else ""
            cover = self._absolutize(cover)
            author_tag = row.select_one(".search_stats span[title='Author'] .a_un_st a")
            author = author_tag.text.strip() if author_tag else "Unknown"
            results.append(
                {
                    "title": title_tag.text.strip(),
                    "author": author,
                    "slug": slug or "",
                    "latest": "",
                    "cover": cover,
                }
            )
        return results

    async def search(self, query: str, page: int = 1) -> tuple[list[dict], int]:
        soup = await self.fetch_url(
            "https://www.scribblehub.com/series-finder/",
            params={"sf": 1, "sh": query, "pg": page},
        )
        novels = self.extract_novel_rows(soup)
        total_pages = _MAX_SEARCH_PAGES
        if not novels:
            total_pages = max(
                1, page - 1
            )  # empty page means we went past the last real page
        return novels, total_pages

    async def read_chapter(self, url: str) -> list[str] | None:
        soup = await self.fetch_url(url)
        # The chapter body used to be id="chp_raw" and is now class="chp_raw";
        # accept either so both layouts parse.
        content = soup.select_one("#chp_raw, .chp_raw")
        if not content:
            return None
        return [p.get_text(strip=True) for p in content.find_all("p")]

    async def cover_url(self, slug: str) -> str:
        url = f"https://www.scribblehub.com/series/{slug}/"
        soup = await self.fetch_url(url)
        img = soup.select_one(".fic_image img")
        if img:
            src = img.get("data-src") or img.get("src") or ""
            return self._absolutize(str(src))
        return ""

    async def browse_genre(self, genre_slug: str) -> list[dict]:
        url = f"https://www.scribblehub.com/genre/{genre_slug}/"
        soup = await self.fetch_url(url)
        return self.extract_novel_rows(soup)

    async def fetch_chapters(self, slug: str) -> list[dict]:
        url = f"https://www.scribblehub.com/series/{slug}/"
        # The series page only renders the latest 15 chapters by default.
        # The "Show all chapters" dropdown works by setting the `toc_show`
        # cookie and reloading, which asks the server for the full table of
        # contents in one response.  (The old admin-ajax.php endpoint is now
        # blocked by Cloudflare's WAF, and ?toc=N is blocked too.)
        soup = await self.fetch_url(url, headers={"Cookie": "toc_show=9999"})
        chapters = []
        links = soup.select(".toc_ol a.toc_a")
        for i, a in enumerate(reversed(links), 1):
            href = str(a.get("href", ""))
            href = self._absolutize(href)
            chapters.append(
                {
                    "num": i,
                    "title": a.text.strip(),
                    "url": href,
                }
            )
        return chapters

    def novel_url(self, slug: str) -> str:
        return f"https://www.scribblehub.com/series/{slug}/"

    async def get_novel_info(self, slug: str) -> dict:
        url = f"https://www.scribblehub.com/series/{slug}/"
        soup = await self.fetch_url(url)
        author_el = soup.select_one(".fic_author a") or soup.select_one(".author a")
        author = author_el.get_text(strip=True) if author_el else "Unknown"
        desc_el = soup.select_one(".wi_fic_desc") or soup.select_one(".description")
        description = (
            desc_el.get_text("\n\n", strip=True)
            if desc_el
            else "No description available."
        )
        return {"author": author, "description": description}
