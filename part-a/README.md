# Part A: product page template + offer banner

One page template (`index.html` + `app.js`) renders any product from a JSON file. An offer banner is driven by a config
file and hides itself outside its dates. Plain HTML, CSS and JavaScript, no build step, no packages.

## Run it (under a minute)

`fetch()` does not work on `file://`, so serve the folder:

```bash
cd part-a
python -m http.server 8000
```

| What | URL |
|---|---|
| Classic Cold Brew | http://localhost:8000/ |
| Hazelnut Cold Brew (second JSON, same template) | http://localhost:8000/?product=hazelnut-cold-brew |
| Preview the banner on another date | add `&now=2027-01-05` (any date) |

## How it works

```
index.html            the template: layout, an inline bottle SVG, empty slots (ids). No product text.
app.js                loads data/<slug>.json, fills the slots; picks the live offer; sticky buy bar
styles.css            mobile-first (written for 375 px, widened at 860 px)
data/*.json           one file per product: name, price, mrp, theme colours, benefits, serve, ingredients, FAQs, reviews
config/offers.json    offers with start/end dates (IST) and optional product filter
```

- **Add a product** = add `data/<slug>.json`, open `?product=<slug>`. No HTML or JS change. The theme colours in the
  JSON also recolour the bottle and the page, so each product looks like itself.
- **Discount and per-bottle price are calculated** from `price`, `mrp` and `pack.count` (₹540 vs ₹600 gives ₹60, 10%, ₹90 a bottle). Nobody types them.
- **Text is inserted with `textContent`**, never `innerHTML`, so a bad value in a JSON file or CMS cannot inject markup.

## Offer banner rules

- An offer is live when `start <= now <= end` (dates carry `+05:30`, so IST is explicit, not the visitor's timezone).
- `products` is optional: omit it for all products, or list slugs. The first live offer wins.
- Outside the dates the banner is `hidden` automatically. It re-checks every minute, so it also disappears if the end time
  passes while the page is open. A missing or invalid date counts as "not live", so a typo hides the banner instead of showing a wrong one.
- If `offers.json` fails to load, the product page still works.
- The config has three offers on purpose: BREW15 (live in December 2026), a Hazelnut "buy 2 get 1" (starts 1 Jan 2027) and an expired launch offer.

## What I tested (headless Chrome, 375 px wide)

| Check | Result |
|---|---|
| Banner on 13 Dec 2026 | BREW15 shows |
| Banner on 31 Dec 2026 23:59:59 IST / 1 Jan 2027 00:00 | shows / hidden (the end edge is exact) |
| 5 Jan 2027: Classic vs Hazelnut | Classic: none. Hazelnut: "Buy 2, get 1 free" |
| 1 Oct 2026 and 1 Feb 2027 | hidden |
| Horizontal scroll at 375 px | none (page width = 375) |
| Unknown `?product=nope` | clear message and the `http.server` hint |
| Buy bar | hidden at the top, appears after scrolling past the main button |
| FAQ open/close | works |

Not tested: real phones, Safari, screen readers, slow networks. Fonts come from Google Fonts with system fallbacks.

## Design notes

Direction: calm and type-led, with the bottle as the one memorable element (its liquid fills once on load; motion is off
for `prefers-reduced-motion`). One typeface pair (Bricolage Grotesque for headings, Instrument Sans for text), a chilled
grey-green background for Classic and a pale sage for Hazelnut, and one accent colour per product. No cards, gradients or
decorative icons. The numbered list is used only for "How to serve", because that really is a sequence.
Design principles were taken from the taste-skill repo (plain copy, one design system, equal left/right edges, quiet
micro-interactions); I did not install its tooling.

## Bonus: releasing this safely on a live store

1. **Preview first.** Deploy the change to an unpublished/preview theme or a branch preview URL, never straight to the live theme.
2. **Test before it goes live.** Open it at 375 px and desktop; run both products; use `?now=` to check the banner just before the start, inside the window, and just after the end; check the unknown-product error state.
3. **Release small.** Ship the template first with the offer off; turn the banner on later by editing only `offers.json`, so a bad offer never needs a code deploy.
4. **Roll out gradually.** Show the new page to a small share of traffic (or one product) and watch add-to-cart rate and JavaScript errors.
5. **Undo plan.** Keep the previous theme/version published as a backup, so rollback is one click (or one `git revert`). To kill just the banner, remove its entry from `offers.json`. If the new page breaks, the old page is still one switch away.

## What I would do next
Real product photos (the bottle is an SVG), a real cart link, JSON-LD product markup for search, Arabic/AED content through
the same JSON shape for the Dubai launch, and a small automated test for the date logic.
