"""BookMyShow Scraper Client with isolated clean context Playwright Firefox bypass."""

from __future__ import annotations
import asyncio
import json
import logging
import re
from typing import Dict, List, Optional, Tuple

from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from models import Showtime, Theatre, DateState

logger = logging.getLogger("bms_monitor.client")


class BookMyShowClient:
    """Client for querying BookMyShow using isolated Playwright Firefox contexts."""

    def __init__(self, city: str = "hyderabad", city_code: str = "HYD", headless: bool = True):
        self.city = city.lower()
        self.city_code = city_code.upper()
        self.headless = headless
        self.playwright = None
        self.browser: Optional[Browser] = None

    async def initialize(self):
        """Start Playwright Firefox if not running."""
        if self.browser:
            return

        logger.info("Starting Playwright Firefox browser...")
        if not self.playwright:
            self.playwright = await async_playwright().start()

        self.browser = await self.playwright.firefox.launch(
            headless=self.headless
        )
        logger.info("Playwright Firefox browser ready.")

    async def close(self):
        """Close browser resources gracefully."""
        if self.browser:
            try:
                await self.browser.close()
            except Exception:
                pass
            self.browser = None
        if self.playwright:
            try:
                await self.playwright.stop()
            except Exception:
                pass
            self.playwright = None

    async def _create_isolated_page(self) -> Tuple[BrowserContext, Page]:
        """Creates a fresh, isolated browser context to prevent Cloudflare session rate-limiting."""
        await self.initialize()
        ctx = await self.browser.new_context(
            viewport={"width": 1366, "height": 900}
        )
        await ctx.add_cookies([
            {"name": "rgn", "value": self.city_code, "domain": ".bookmyshow.com", "path": "/"}
        ])
        page = await ctx.new_page()
        page.set_default_timeout(45000)
        return ctx, page

    def _parse_initial_state(self, html: str) -> Optional[Dict]:
        """Extracts and decodes window.__INITIAL_STATE__ JSON from page HTML."""
        marker = "window.__INITIAL_STATE__ = "
        idx = html.find(marker)
        if idx == -1:
            return None
        start = idx + len(marker)
        try:
            decoder = json.JSONDecoder()
            data, _ = decoder.raw_decode(html[start:])
            return data
        except Exception as e:
            logger.warning(f"Error decoding window.__INITIAL_STATE__: {e}")
            return None

    def _format_date_code(self, date_str: str) -> str:
        """Converts YYYY-MM-DD or other formats into YYYYMMDD."""
        clean = re.sub(r"[^\d]", "", date_str)
        if len(clean) == 8:
            return clean
        match = re.search(r"(\d{4})[-/]?(\d{2})[-/]?(\d{2})", date_str)
        if match:
            return f"{match.group(1)}{match.group(2)}{match.group(3)}"
        return date_str

    async def fetch_page_html(self, target_url: str) -> str:
        """Fetches page HTML using a fresh isolated context."""
        ctx, page = await self._create_isolated_page()
        try:
            logger.debug(f"Navigating to {target_url}")
            await page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(2500)
            return await page.content()
        finally:
            await page.close()
            await ctx.close()

    async def fetch_available_movies(self) -> List[Dict[str, str]]:
        """Fetches all movies currently listed across BookMyShow home, explore, and upcoming sections."""
        logger.info(f"Fetching list of movies on BookMyShow {self.city.title()}...")
        ctx, page = await self._create_isolated_page()
        try:
            urls_to_check = [
                f"https://in.bookmyshow.com/explore/home/{self.city}",
                f"https://in.bookmyshow.com/explore/movies-{self.city}",
                f"https://in.bookmyshow.com/explore/upcoming-movies-{self.city}"
            ]
            movies = []
            seen = set()

            for target_url in urls_to_check:
                try:
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
                    await page.wait_for_timeout(2000)

                    links = await page.eval_on_selector_all(
                        "a[href*='/movies/']",
                        "els => els.map(e => ({href: e.href, text: e.innerText}))"
                    )

                    for l in links:
                        m = re.search(r"/movies/(?:([^/]+)/)?([^/]+)/(ET\d+)", l["href"])
                        if m:
                            slug = m.group(2)
                            ev_id = m.group(3)
                            if ev_id not in seen:
                                seen.add(ev_id)
                                lines = [x.strip() for x in l["text"].split("\n") if x.strip()]
                                title = lines[0] if lines else slug.replace("-", " ").title()
                                info = " | ".join(lines[1:]) if len(lines) > 1 else ""
                                movies.append({
                                    "title": title,
                                    "slug": slug,
                                    "event_id": ev_id,
                                    "url": l["href"],
                                    "info": info
                                })
                except Exception as e:
                    logger.debug(f"Failed to scan {target_url}: {e}")

            # Save to available_movies.json and city-specific cache for user convenience
            if movies:
                try:
                    with open(f"available_movies_{self.city}.json", "w", encoding="utf-8") as out:
                        json.dump(movies, out, indent=2)
                    with open("available_movies.json", "w", encoding="utf-8") as out:
                        json.dump(movies, out, indent=2)
                    logger.info(f"Saved {len(movies)} available movies to available_movies.json")
                except Exception as e:
                    logger.warning(f"Could not write available_movies.json: {e}")

            return movies
        finally:
            await page.close()
            await ctx.close()

    async def resolve_movie_info(self, movie_title: str, movie_url: Optional[str] = None) -> Tuple[Optional[str], Optional[str], Optional[str], bool]:
        """
        Resolves (movie_slug, event_id, direct_url, booking_open).
        If movie_url is provided, parses it directly.
        Otherwise checks the explore page and probes common slug patterns.
        """
        if movie_url:
            m = re.search(r"/movies/(?:([^/]+)/)?([^/]+)/(?:buytickets/)?(ET\d+)", movie_url)
            if m:
                return m.group(2), m.group(3), movie_url, True
            m2 = re.search(r"/(ET\d+)", movie_url)
            if m2:
                slug = movie_title.lower().replace(" ", "-")
                return slug, m2.group(1), movie_url, True

        logger.info(f"Looking for movie '{movie_title}' on BookMyShow {self.city}...")
        movies = await self.fetch_available_movies()

        title_clean = movie_title.lower().strip()
        title_slug = re.sub(r"[^a-zA-Z0-9]+", "-", title_clean).strip("-")
        core_keywords = [w for w in re.sub(r"[^a-z0-9]", " ", title_clean).split() if w not in {"the", "a", "an", "movie"}]

        for mv in movies:
            mv_title_lower = mv["title"].lower()
            mv_slug_lower = mv["slug"].lower()
            text_match = title_clean in mv_title_lower or mv_title_lower in title_clean
            href_match = title_slug in mv_slug_lower
            keyword_match = any(kw in mv_title_lower or kw in mv_slug_lower for kw in core_keywords) if core_keywords else False

            if text_match or href_match or keyword_match:
                slug = mv["slug"]
                event_id = mv["event_id"]
                logger.info(f"Found movie '{movie_title}': slug={slug}, event_id={event_id}")

                # Check booking open on movie page
                ctx, page = await self._create_isolated_page()
                try:
                    await page.goto(mv["url"], wait_until="domcontentloaded", timeout=30000)
                    await page.wait_for_timeout(2000)
                    btn = page.get_by_role("button", name=re.compile(r"Book tickets", re.I))
                    booking_open = await btn.count() > 0
                    return slug, event_id, mv["url"], booking_open
                finally:
                    await page.close()
                    await ctx.close()

        logger.info(f"Movie '{movie_title}' not currently listed on explore page (see available_movies.json).")
        return title_slug, None, None, False

    async def check_movie_booking_open(self, movie_slug: str, event_id: Optional[str], movie_url: Optional[str]) -> bool:
        """Checks if Book Tickets button is active for the movie."""
        target_url = movie_url or f"https://in.bookmyshow.com/movies/{self.city}/{movie_slug}/{event_id or ''}"
        html = await self.fetch_page_html(target_url)
        return "Book tickets" in html or "book tickets" in html

    async def fetch_showtimes_for_date(
        self,
        movie_slug: str,
        event_id: str,
        date_code: str
    ) -> Tuple[DateState, List[str]]:
        """
        Fetches showtimes for a specific date.
        Returns (DateState, available_dates_in_carousel).
        """
        date_code_clean = self._format_date_code(date_code)
        target_url = (
            f"https://in.bookmyshow.com/movies/{self.city}/{movie_slug}/buytickets/"
            f"{event_id}/{date_code_clean}"
        )
        logger.debug(f"Fetching showtimes from {target_url}")

        html = await self.fetch_page_html(target_url)
        state_json = self._parse_initial_state(html)

        available_dates: List[str] = []
        theatres: Dict[str, Theatre] = {}

        if not state_json:
            logger.warning(f"No initial state found in HTML for {target_url}")
            return DateState(date_code=date_code, available=False, theatres={}), []

        q = state_json.get("showtimesFunctionalApi", {}).get("queries", {})
        dyn_keys = [k for k in q.keys() if "fetchPrimaryDynamic" in k]
        if not dyn_keys:
            return DateState(date_code=date_code, available=False, theatres={}), []

        query_data = q[dyn_keys[0]].get("data", {}).get("data", {})

        # Extract available dates from topStickyWidgets
        top_widgets = query_data.get("topStickyWidgets", [])
        for w in top_widgets:
            if w.get("type") == "horizontal-block-list":
                for item in w.get("data", []):
                    d_id = item.get("id")
                    if d_id:
                        available_dates.append(str(d_id))

        is_date_available = date_code_clean in available_dates
        if not is_date_available:
            return DateState(date_code=date_code, available=False, theatres={}), available_dates

        # Extract venues and showtimes from showtimeWidgets
        showtime_widgets = query_data.get("showtimeWidgets", [])
        for w in showtime_widgets:
            if w.get("type") == "groupList":
                for group in w.get("data", []):
                    for v_card in group.get("data", []):
                        if v_card.get("type") == "venue-card":
                            v_info = v_card.get("additionalData", {})
                            venue_code = v_info.get("venueCode") or v_card.get("id")
                            venue_name = v_info.get("venueName")

                            if not venue_code or not venue_name:
                                continue

                            shows_dict: Dict[str, Showtime] = {}
                            for section in v_card.get("showtimesSections", []):
                                for s in section.get("showtimes", []):
                                    s_data = s.get("additionalData", {})
                                    session_id = s_data.get("sessionId") or s.get("id")
                                    show_time = s.get("title") or s_data.get("showTime")
                                    avail_status = str(s_data.get("availStatus", "1"))
                                    attributes = s_data.get("attributes") or s.get("screenAttr", "")

                                    booking_link = (
                                        f"https://in.bookmyshow.com/buytickets/{movie_slug}-{self.city}/"
                                        f"movie-{self.city_code.lower()}-{event_id}-MT/{date_code_clean}"
                                    )

                                    if session_id and show_time:
                                        shows_dict[session_id] = Showtime(
                                            session_id=session_id,
                                            show_time=show_time,
                                            date_code=date_code_clean,
                                            theatre_name=venue_name,
                                            theatre_code=venue_code,
                                            avail_status=avail_status,
                                            attributes=attributes,
                                            booking_link=booking_link
                                        )

                            theatres[venue_code] = Theatre(
                                theatre_code=venue_code,
                                theatre_name=venue_name,
                                shows=shows_dict
                            )

        return DateState(date_code=date_code, available=True, theatres=theatres), available_dates

