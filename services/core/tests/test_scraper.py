"""Parsers against saved real result pages: exact values, an old layout, a special draw and broken pages."""
from __future__ import annotations

from datetime import date

import pytest

from sgpools import scraper


def test_toto_latest(page):
    r = scraper.parse_toto(page("toto_4247.html"), 4247)
    assert (r.draw_no, r.draw_date) == (4247, date(2026, 12, 28))
    assert r.numbers == [3, 17, 20, 24, 26, 29]
    assert r.additional == 32
    assert r.group1_prize == 5_943_021
    assert r.prizes == [(1, 5_943_021, 1), (2, 120_902, 5), (3, 1_506, 276), (4, 352, 644),
                        (5, 50, 14_785), (6, 25, 16_504), (7, 10, 252_795)]


def test_toto_old_layout_first_649_draw(page):
    r = scraper.parse_toto(page("toto_2995.html"), 2995)
    assert (r.draw_no, r.draw_date) == (2995, date(2014, 10, 9))
    assert r.numbers == [11, 12, 25, 28, 34, 47] and r.additional == 15
    assert r.group1_prize == 2_085_106
    assert len(r.prizes) == 7 and r.prizes[-1] == (7, 10, 102_478)


def test_toto_special_draw(page):
    """Draw 4206 was a Friday special draw; it parses like any other."""
    r = scraper.parse_toto(page("toto_4206_special.html"), 4206)
    assert (r.draw_no, r.draw_date) == (4206, date(2026, 8, 7))
    assert r.numbers == [5, 7, 30, 33, 36, 46] and r.additional == 44
    assert r.group1_prize == 5_134_521


def test_fourd_latest(page):
    r = scraper.parse_fourd(page("fourd_5580.html"), 5580)
    assert (r.draw_no, r.draw_date) == (5580, date(2026, 12, 27))
    assert (r.first, r.second, r.third) == ("0361", "4361", "8783")  # leading zero kept
    assert r.starter == ["0557", "1507", "2057", "3798", "4914", "5791", "5882", "6956", "9484", "9912"]
    assert r.consolation == ["2034", "2501", "3771", "3888", "4968", "5127", "5245", "5997", "8126", "9699"]


def test_fourd_old_layout_2000_with_repeated_number(page):
    r = scraper.parse_fourd(page("fourd_1419.html"), 1419)
    assert (r.draw_no, r.draw_date) == (1419, date(2000, 1, 1))
    assert (r.first, r.second, r.third) == ("2141", "1637", "7273")
    assert r.consolation.count("0089") == 2  # the same number can win twice in one draw
    assert len(r.starter) == len(r.consolation) == 10


def test_fourd_2003(page):
    r = scraper.parse_fourd(page("fourd_1991.html"), 1991)
    assert (r.first, r.second, r.third) == ("6136", "9361", "3781")
    assert r.draw_date == date(2003, 11, 8)


@pytest.mark.parametrize("name", ["toto_4247.html", "toto_2995.html", "toto_4206_special.html"])
def test_a_finished_toto_page_is_complete(page, name):
    html = page(name)
    assert scraper.complete(scraper.parse_toto(html))
    assert not scraper.complete(scraper.parse_toto(html.replace("tableWinningShares", "x")))


def test_wrong_draw_number_is_rejected(page):
    with pytest.raises(ValueError, match="expected 4246"):
        scraper.parse_toto(page("toto_4247.html"), 4246)
    with pytest.raises(ValueError, match="expected 5579"):
        scraper.parse_fourd(page("fourd_5580.html"), 5579)


def test_broken_toto_page_missing_number(page):
    html = page("toto_4247.html").replace("class='win3'", "class='gone'").replace('class="win3"', 'class="gone"')
    with pytest.raises(ValueError, match="win3"):
        scraper.parse_toto(html, 4247)


def test_broken_toto_page_bad_number(page):
    html = page("toto_4247.html").replace("class='win3'>20<", "class='win3'>50<")
    assert html != page("toto_4247.html")
    with pytest.raises(ValueError, match="bad numbers"):
        scraper.parse_toto(html, 4247)


def test_broken_fourd_page_truncated(page):
    html = page("fourd_5580.html")
    with pytest.raises(ValueError):
        scraper.parse_fourd(html[: html.index("tbodyStarterPrizes")], 5580)


def test_broken_fourd_bad_first_prize(page):
    html = page("fourd_5580.html").replace(">0361<", ">361<", 1)
    with pytest.raises(ValueError, match="tdFirstPrize"):
        scraper.parse_fourd(html, 5580)


def test_empty_and_error_pages():
    for html in ("", "<html><body>Service unavailable</body></html>"):
        with pytest.raises(ValueError):
            scraper.parse_toto(html)
        with pytest.raises(ValueError):
            scraper.parse_fourd(html)


def test_draw_list(page):
    refs = scraper.parse_draw_list(page("toto_draw_list.html"))
    assert len(refs) == 313
    assert refs[0].draw_no == 4247 and refs[0].draw_date == date(2026, 12, 28)
    assert refs[0].querystring == "sppl=RHJhd051bWJlcj00MjQ3"
    assert refs[-1].draw_no == 3935
    assert all(not r.cancelled for r in refs)
    # the result page's query string is base64("DrawNumber=<n>"), so any draw can be referenced
    assert scraper.draw_ref(4247).querystring == refs[0].querystring
