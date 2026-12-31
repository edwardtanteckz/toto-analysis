---
summary: "The look of the site: colour tokens, type, layout and chart rules, for light and dark themes."
---

# Design system

**Up:** [design](README.md) · Code: `services/web/website/static/base.css`, `charts.js`, `nav.js`

A calm status page: white cards on a light ground, one ink colour, and colour only where it means something.

## Colour

Use the tokens in `base.css`, never a hex value in a page. Dark values are chosen, not inverted: change both.

| Tokens | For |
| --- | --- |
| `--surface-0`, `-1`, `-2` | page, card, quiet fill |
| `--text-1`, `-2`, `-3`, `--link` | text, from strong to quiet |
| `--series-1` … `--series-6` | categories, in this order |
| `--div-neg`, `--div-mid`, `--div-pos` | below and above expected |
| `--good…`, `--warn…`, `--bad…` | states, always with an icon or a word |
| `--band`, `--band-bg`, `--limit`, `--out` | a normal range, its limits, a value outside it |

## Type and layout

- System sans-serif; `--mono` for codes and hashes. Body 15px, page title 36px, card title 18px. Sentence case.
- Page width up to 1200px. Cards on a 12-column grid (`c6`, `c12`) that becomes one column on a phone.
- Buttons and header links are at least 44px high. Focus is always visible.
- The page itself never scrolls sideways; a wide table scrolls inside `.table-scroll`. Put the column that matters most first.

## Charts

- `charts.js` draws with WebGL and has no dependencies. Without WebGL, the tables still show.
- One axis per chart. A legend for two or more series. Text in text colours, not series colours.
- Every chart has a tooltip, a text description (`aria`) and a table with the same figures.
- Say what is unusual in words. A coloured mark alone is not enough.

## Wording

Short and plain. State the result, then what it means, then the limit. Never "proven fair", never a promise about a pick.

## Before calling it done

Look at the page in light and dark, at 1280px and at 390px, for both games, with the browser console open.
