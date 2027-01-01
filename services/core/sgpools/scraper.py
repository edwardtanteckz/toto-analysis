"""Scrapers for Singapore Pools TOTO and 4D public result pages."""
from __future__ import annotations

import base64
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

BASE = "https://www.singaporepools.com.sg"
ARCHIVE = f"{BASE}/DataFileArchive/Lottery/Output"
TOTO_LIST_URL = f"{ARCHIVE}/toto_result_draw_list_en.html"
FOURD_LIST_URL = f"{ARCHIVE}/fourd_result_draw_list_en.html"
TOTO_NEXT_URL = f"{ARCHIVE}/toto_next_draw_estimate_en.html"
TOTO_RESULT_URL = f"{BASE}/en/product/sr/Pages/toto_results.aspx?{{qs}}"
FOURD_RESULT_URL = f"{BASE}/en/product/Pages/4d_results.aspx?{{qs}}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120 Safari/537.36"
    )
}
REQUEST_DELAY_S = 1.0

_session = requests.Session()
_session.headers.update(HEADERS)
_last_request = 0.0


def _get(url: str, retries: int = 3) -> str:
    """Polite GET: at most one request per REQUEST_DELAY_S, with retries."""
    global _last_request
    for attempt in range(1, retries + 1):
        wait = REQUEST_DELAY_S - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        try:
            _last_request = time.monotonic()
            r = _session.get(url, timeout=30)
            r.raise_for_status()
            return r.text
        except requests.RequestException:
            if attempt == retries:
                raise
            time.sleep(2 * attempt)
    raise RuntimeError("unreachable")


def _parse_date(text: str) -> date:
    # e.g. "Thu, 12 Nov 2026"
    return datetime.strptime(text.strip(), "%a, %d %b %Y").date()


def _money(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else None


@dataclass
class DrawRef:
    draw_no: int
    draw_date: date
    querystring: str
    cancelled: bool = False


def parse_draw_list(html: str) -> list[DrawRef]:
    """Draw references from a draw-list page (one <option> per draw)."""
    soup = BeautifulSoup(html, "html.parser")
    refs = []
    for opt in soup.find_all("option"):
        # BeautifulSoup lower-cases attribute names.
        qs = opt.get("querystring")
        if not qs or not opt.get("value"):
            continue
        refs.append(
            DrawRef(
                draw_no=int(opt["value"]),
                draw_date=_parse_date(opt.get_text()),
                querystring=qs,
                cancelled=bool((opt.get("iscancelled") or "").strip()),
            )
        )
    return refs


def _draw_list(url: str) -> list[DrawRef]:
    return parse_draw_list(_get(url))


def toto_draw_list() -> list[DrawRef]:
    return _draw_list(TOTO_LIST_URL)


def fourd_draw_list() -> list[DrawRef]:
    return _draw_list(FOURD_LIST_URL)


TOTO_PRIZE_GROUPS = 7


@dataclass
class TotoResult:
    draw_no: int
    draw_date: date
    numbers: list[int]
    additional: int
    group1_prize: int | None
    prizes: list[tuple[int, int | None, int | None]] = field(default_factory=list)


def _text(soup, cls) -> str:
    el = soup.find(class_=cls)
    if el is None:
        raise ValueError(f"missing element .{cls}")
    return el.get_text(" ", strip=True)


def fetch_toto(ref: DrawRef) -> TotoResult:
    return parse_toto(_get(TOTO_RESULT_URL.format(qs=ref.querystring)), ref.draw_no)


def parse_toto(html: str, expected_draw_no: int | None = None) -> TotoResult:
    """Parse a TOTO result page. Raises ValueError on a page that is not a complete result."""
    soup = BeautifulSoup(html, "html.parser")
    block = soup.find(class_="divSingleDraw") or soup
    draw_no = int(re.sub(r"\D", "", _text(block, "drawNumber")) or 0)
    if expected_draw_no is not None and draw_no != expected_draw_no:
        raise ValueError(f"TOTO page returned draw {draw_no}, expected {expected_draw_no}")
    numbers = sorted(int(_text(block, f"win{i}")) for i in range(1, 7))
    additional = int(_text(block, "additional"))
    if len(set(numbers + [additional])) != 7 or not all(1 <= n <= 49 for n in numbers + [additional]):
        raise ValueError(f"TOTO draw {draw_no}: bad numbers {numbers} + {additional}")
    prizes = []
    table = block.find(class_="tableWinningShares")
    if table is not None:
        for tr in table.find_all("tr"):
            tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            m = re.match(r"Group\s*(\d)", tds[0]) if len(tds) == 3 else None
            if m:
                prizes.append((int(m.group(1)), _money(tds[1]), _money(tds[2])))
    jp = block.find(class_="jackpotPrize")
    return TotoResult(
        draw_no=draw_no,
        draw_date=_parse_date(_text(block, "drawDate")),
        numbers=numbers,
        additional=additional,
        group1_prize=_money(jp.get_text()) if jp else None,
        prizes=prizes,
    )


@dataclass
class FourDResult:
    draw_no: int
    draw_date: date
    first: str
    second: str
    third: str
    starter: list[str]
    consolation: list[str]


FOURD_PRIZES_PER_LIST = 10  # starter and consolation normally have 10 numbers each (23 winners in all)


def draw_ref(draw_no: int) -> DrawRef:
    """Reference to any TOTO or 4D draw by number, including draws older than the ~3-year draw lists.

    The result page's query string is just base64("DrawNumber=<n>"); the draw date is only known
    once the page is fetched, so it is left as date.min here.
    """
    qs = "sppl=" + base64.b64encode(f"DrawNumber={draw_no}".encode()).decode()
    return DrawRef(draw_no=draw_no, draw_date=date.min, querystring=qs)


def fetch_fourd(ref: DrawRef) -> FourDResult:
    return parse_fourd(_get(FOURD_RESULT_URL.format(qs=ref.querystring)), ref.draw_no)


def parse_fourd(html: str, expected_draw_no: int | None = None) -> FourDResult:
    """Parse a 4D result page. Raises ValueError on a page that is not a complete result."""
    soup = BeautifulSoup(html, "html.parser")
    draw_no = int(re.sub(r"\D", "", _text(soup, "drawNumber")) or 0)
    if expected_draw_no is not None and draw_no != expected_draw_no:
        raise ValueError(f"4D page returned draw {draw_no}, expected {expected_draw_no}")

    def nums(cls):
        body = soup.find(class_=cls)
        if body is None:
            raise ValueError(f"draw {draw_no}: missing .{cls}")
        cells = [td.get_text(strip=True) for td in body.find_all("td")]
        found = [c for c in cells if re.fullmatch(r"\d{4}", c)]
        if not found:
            raise ValueError(f"draw {draw_no}: no 4-digit numbers in .{cls}")
        if len(found) != FOURD_PRIZES_PER_LIST:
            # Some early draws (e.g. 500, 1991) genuinely list fewer numbers on the official page.
            log.warning("4D draw %d: %d numbers in .%s (expected %d)", draw_no, len(found), cls, FOURD_PRIZES_PER_LIST)
        return found

    def top(cls):
        n = _text(soup, cls)
        if not re.fullmatch(r"\d{4}", n):
            raise ValueError(f"draw {draw_no}: bad .{cls} value {n!r}")
        return n

    return FourDResult(
        draw_no=draw_no,
        draw_date=_parse_date(_text(soup, "drawDate")),
        first=top("tdFirstPrize"),
        second=top("tdSecondPrize"),
        third=top("tdThirdPrize"),
        starter=nums("tbodyStarterPrizes"),
        consolation=nums("tbodyConsolationPrizes"),
    )


def complete(result: TotoResult | FourDResult) -> bool:
    """Whether the page already showed everything. Right after a draw the numbers can be out before the prize table."""
    if isinstance(result, FourDResult):
        return len(result.starter) == len(result.consolation) == FOURD_PRIZES_PER_LIST
    shares = {group: winning for group, _, winning in result.prizes}
    return len(shares) == TOTO_PRIZE_GROUPS and bool(shares[TOTO_PRIZE_GROUPS]) and result.group1_prize is not None


@dataclass
class NextToto:
    draw_date: date
    est_jackpot: int | None
    raw_jackpot: str


def fetch_next_toto() -> NextToto:
    soup = BeautifulSoup(_get(TOTO_NEXT_URL), "html.parser")
    raw_date = _text(soup, "toto-draw-date")  # "Mon, 16 Nov 2026 , 6.30pm"
    d = _parse_date(raw_date.split(",")[0] + "," + raw_date.split(",")[1])
    jackpot_el = soup.find("span")
    raw_jp = jackpot_el.get_text(strip=True) if jackpot_el else ""
    return NextToto(draw_date=d, est_jackpot=_money(raw_jp), raw_jackpot=raw_jp)
