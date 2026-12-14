# Part A: Product Page Template + Offer Banner

An editorial, mobile-first D2C product page template (`index.html` + `app.js` + `styles.css`) that renders any product from a JSON file, paired with a date-controlled offer banner (`config/offers.json`) that hides automatically outside active dates. Plain HTML, CSS, and JavaScript — no build step, no frameworks, no npm packages.

## Run it (under a minute)

`fetch()` requires HTTP rather than `file://`, so serve the folder:

```bash
cd part-a
python -m http.server 8000
```

| What | URL |
|---|---|
| Classic Cold Brew (default) | http://localhost:8000/ |
| Hazelnut Cold Brew (second JSON, same template) | http://localhost:8000/?product=hazelnut-cold-brew |
| Preview the banner on another date | add `&now=2027-01-05` (or `&now=2027-02-01` to see it hidden) |

## How it works

```
index.html            D2C storefront template: offer bar, sticky header, breadcrumbs, 3-view gallery, buy box, spec sheet, reviews, FAQ, footer, bag drawer
app.js                reads data/<slug>.json + config/offers.json, renders everything safely via textContent, manages pack math, filters, and bag
styles.css            editorial D2C system (375 px mobile-first -> 900 px+ 2-column layout) using Fraunces, Plus Jakarta Sans & JetBrains Mono
data/*.json           all product copy, prices, theme colours, tasting notes, brew profile, benefits, serve steps, specs, FAQs, and reviews
config/offers.json    promotions with explicit +05:30 (IST) start/end dates and optional product scoping
```

- **Zero hard-coded product copy:** Every word, price, spec, and theme colour (`--bg`, `--surface`, `--tint`, `--ink`, `--accent`, `--liquid`, `--carton`, `--garnish`) comes from `data/<slug>.json`. Adding another SKU requires only a new JSON file and `?product=<slug>`.
- **Multi-view gallery & bottle label:** Visitors can switch between the **6-Pack & Pour** illustration, **1:1 Serving Guide**, and **FSSAI-style Bottle Label** driven directly from `specs` and `ingredients`.
- **Conversion buy box:** Includes dynamic flavour swatch cards, a `1× / 2× / 3× 6-Pack` bundle selector that updates MRP/discount/per-bottle pricing live, a slide-over Bag Drawer with `₹499` free-shipping progress (`sessionStorage`), and a sticky mobile buy bar (`IntersectionObserver` + `inert`).
- **Interactive reviews & clean DOM safety:** Buyers can filter reviews by star rating (`All`, `5 Stars`, `4 Stars`), and all JSON text is inserted via `textContent` (never `innerHTML`) so malformed data cannot inject HTML/script markup.

## Offer banner rules

- An offer is live when `start <= now <= end` (explicit `+05:30` IST timestamps).
- `products` is optional: omit it for storewide offers, or pass slugs for flavour-specific promos. First live match wins.
- Outside active dates, `#offer` is `hidden` automatically and re-evaluated every 60 seconds. Missing or invalid dates evaluate to inactive so broken config never leaks a stale promo.
- `config/offers.json` ships with three offers: `BREW15` (Dec 2026), Hazelnut `"Buy 2 Hazelnut packs, get 1 free"` (1–10 Jan 2027), and an expired Nov 2026 launch offer.

## Verification

- `node --check part-a/app.js` passes with zero errors.
- JSON validation and local HTTP serving of `/`, `styles.css`, `app.js`, `config/offers.json`, `data/classic-cold-brew.json`, and `data/hazelnut-cold-brew.json` all return HTTP `200`.
- Mobile header collapses the `"Bag"` text label below `440 px` and fits `375 px` viewports cleanly without horizontal overflow.

## Bonus: releasing this safely on a live store

1. **Preview first.** Deploy to an unpublished preview theme or branch preview URL, never straight to production.
2. **Test boundaries before launch.** Check `375 px` and desktop viewports for both products; test `?now=` right before start, inside the window, and right after end; verify unknown `?product=` error state.
3. **Decouple code from promos.** Ship the template first with no active offer, then enable promotions solely via `config/offers.json` so toggling a promo never requires a code deploy.
4. **Gradual rollout.** Roll out to a small percentage of traffic or one SKU while monitoring add-to-cart rate and console errors.
5. **Instant rollback.** Keep the previous theme version ready for one-click revert (`git revert`), or remove an offer object from `offers.json` to take a promo down immediately.
