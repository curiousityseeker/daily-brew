"use strict";
/* Reads data/<slug>.json and config/offers.json, then fills <template id="tpl"> in index.html.
   All JSON strings are inserted with textContent (never innerHTML) so data cannot inject markup. */

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const rupees = (n) => "₹" + Number(n).toLocaleString("en-IN");
const params = new URLSearchParams(location.search);
const slug = (params.get("product") || "classic-cold-brew").replace(/[^a-z0-9-]/gi, "");

async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(url + " returned " + res.status);
  return res.json();
}

let toastTimer = null;
function showToast(msg) {
  const box = $("toast");
  box.textContent = msg;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, 2200);
}

/* ---------- Offer banner ---------- */

// Add ?now=2027-01-05T10:00:00%2B05:30 to the URL to preview an offer on a given date.
function currentTime() {
  const raw = params.get("now");
  const t = raw ? new Date(raw) : null;
  return t && !isNaN(t) ? t : new Date();
}

function pickOffer(offers, productSlug, at) {
  return offers.find((o) =>
    (!o.products || o.products.includes(productSlug)) && at >= new Date(o.start) && at <= new Date(o.end)) || null;
}

function renderOffer(box, offers) {
  const o = pickOffer(offers, slug, currentTime());
  box.hidden = !o;
  box.replaceChildren();
  if (!o) return;

  box.append(el("strong", null, o.text));
  if (o.code) {
    const btn = el("button", "code", o.code);
    btn.type = "button";
    btn.setAttribute("aria-label", "Copy code " + o.code);
    btn.onclick = () => {
      navigator.clipboard?.writeText(o.code).then(() => {
        btn.textContent = "COPIED";
        showToast("Code " + o.code + " copied");
        setTimeout(() => (btn.textContent = o.code), 1500);
      }, () => showToast("Use code: " + o.code));
    };
    box.append(btn);
  }
  const ends = new Date(o.end).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" });
  box.append(el("span", "meta", (o.note ? o.note + " " : "") + "Ends " + ends + "."));
}

async function initOffer() {
  try {
    const { offers } = await getJSON("config/offers.json");
    renderOffer($("offer"), offers);
    setInterval(() => renderOffer($("offer"), offers), 60000);
  } catch (err) {
    console.warn("Offer banner skipped:", err.message);
  }
}

/* ---------- Bag / drawer ---------- */

const BAG_KEY = "daily_brew_bag_v2";
const FREE_SHIP_THRESHOLD = 499;
let activeProduct = null;
let selectedPacks = 1;

function loadBag() {
  try {
    const raw = sessionStorage.getItem(BAG_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveBag(items) {
  try {
    sessionStorage.setItem(BAG_KEY, JSON.stringify(items));
  } catch { /* ignore storage restrictions */ }
}

function updateBagUI() {
  const items = loadBag();
  const count = items.reduce((s, x) => s + x.qty, 0);
  const subtotal = items.reduce((s, x) => s + x.price * x.qty, 0);
  $("bag-count").textContent = String(count);

  const list = $("drawer-items");
  const foot = $("drawer-foot");
  list.replaceChildren();
  $("checkout-note").hidden = true;

  if (!items.length) {
    foot.hidden = true;
    list.append(el("p", "muted", "Your bag is empty. Pick a 6-pack to preview your order summary."));
    return;
  }

  foot.hidden = false;
  for (const item of items) {
    const row = el("div", "drawer-item");
    const info = el("div");
    info.append(
      el("strong", null, item.name),
      el("span", "muted", `${item.packLabel} · ${rupees(item.price)} / pack`)
    );
    const actions = el("div", "drawer-item-actions");
    const dec = el("button", "mini-btn", "−");
    dec.type = "button";
    dec.setAttribute("aria-label", "Remove one " + item.name);
    dec.onclick = () => changeBagQty(item.slug, -1);

    const qty = el("span", null, String(item.qty));
    const inc = el("button", "mini-btn", "+");
    inc.type = "button";
    inc.setAttribute("aria-label", "Add one " + item.name);
    inc.onclick = () => changeBagQty(item.slug, 1);

    actions.append(dec, qty, inc);
    row.append(info, actions);
    list.append(row);
  }

  $("drawer-shipping").textContent = subtotal >= FREE_SHIP_THRESHOLD
    ? "Free chilled delivery across India unlocked."
    : `Add ${rupees(FREE_SHIP_THRESHOLD - subtotal)} more for free delivery.`;
  $("drawer-subtotal").textContent = rupees(subtotal);
}

function addToBag(p, packs) {
  const items = loadBag();
  const existing = items.find((x) => x.slug === p.slug);
  if (existing) {
    existing.qty = Math.min(10, existing.qty + packs);
  } else {
    items.push({
      slug: p.slug,
      name: p.name,
      price: p.price,
      packLabel: `${p.pack.count} × ${p.pack.size}`,
      qty: packs,
    });
  }
  saveBag(items);
  updateBagUI();
  openDrawer(); // the drawer itself confirms the add, so no toast
}

function changeBagQty(itemSlug, delta) {
  const items = loadBag()
    .map((x) => (x.slug === itemSlug ? { ...x, qty: x.qty + delta } : x))
    .filter((x) => x.qty > 0);
  saveBag(items);
  updateBagUI();
}

function openDrawer() {
  $("drawer-backdrop").hidden = false;
  $("cart-drawer").hidden = false;
  document.body.classList.add("no-scroll");
  $("drawer-close").focus();
}

function closeDrawer() {
  const wasInside = $("cart-drawer").contains(document.activeElement);
  $("drawer-backdrop").hidden = true;
  $("cart-drawer").hidden = true;
  document.body.classList.remove("no-scroll");
  if (wasInside) $("bag-btn").focus();
}

/* ---------- Product rendering ---------- */

function stars(n, label) {
  const s = el("span", "stars", "★".repeat(n) + "☆".repeat(5 - n));
  s.setAttribute("role", "img");
  s.setAttribute("aria-label", label || n + " out of 5 stars");
  return s;
}

function productHref(targetSlug) {
  const next = new URLSearchParams(params);
  next.set("product", targetSlug);
  return "?" + next.toString();
}

function initials(name) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
}

function renderReviewsList(items, filterStars) {
  const box = $("reviews");
  box.replaceChildren();
  const visible = filterStars === "all"
    ? items
    : items.filter((x) => String(x.stars) === filterStars);

  if (!visible.length) {
    box.append(el("p", "muted", "No reviews in this star filter yet."));
    return;
  }

  for (const x of visible) {
    const li = el("li", "review-card");
    const top = el("div", "review-top");
    const who = el("div", "reviewer-id");
    const metaWrap = el("div");
    metaWrap.append(
      el("strong", null, x.name),
      el("span", null, `${x.city} · ${x.flavour || "6-Pack"}`)
    );
    who.append(el("span", "avatar", initials(x.name)), metaWrap);

    const right = el("div", "review-rating-col");
    right.append(stars(x.stars), el("div", "verified-chip", "VERIFIED BUYER"));
    top.append(who, right);

    li.append(top, el("p", null, x.text));
    box.append(li);
  }
}

function renderProduct(p) {
  activeProduct = p;
  selectedPacks = 1;

  for (const [k, v] of Object.entries(p.theme || {})) {
    document.documentElement.style.setProperty("--" + k, v);
  }
  document.title = p.name + " | Daily Brew";
  document.querySelector('meta[name="description"]').content = p.description || p.tagline;
  $("app").replaceChildren($("tpl").content.cloneNode(true));

  $("crumb-cat").textContent = p.breadcrumb || "Cold Brew";
  $("crumb-name").textContent = p.shortName || p.label;
  $("batch-pill").textContent = p.badge || `${p.pack.count} × ${p.pack.size}`;

  // Flavour name on the bottle and carton. Shrink the font so long names fit their label.
  const fit = (box, k) => Math.min(16, box / (p.label.length * k));
  $("carton-label").textContent = p.label.toUpperCase();
  $("label").textContent = p.label;
  $("label").setAttribute("font-size", fit(60, 0.6));
  $("carton-label").setAttribute("font-size", fit(76, 0.72));
  $("bottle-size").textContent = p.pack.size.toUpperCase();

  $("label-card-title").textContent = p.name;
  $("label-card-ing").textContent = p.ingredients;
  for (const sp of p.specs || []) {
    const row = el("div");
    row.append(el("dt", null, sp.label), el("dd", null, sp.value));
    $("label-card-specs").append(row);
  }

  for (const note of p.tastingNotes || []) {
    $("tasting-row").append(el("span", null, note));
  }

  // Gallery tabs
  document.querySelectorAll(".gal-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".gal-tab").forEach((t) => {
        t.classList.remove("is-active");
        t.setAttribute("aria-selected", "false");
      });
      tab.classList.add("is-active");
      tab.setAttribute("aria-selected", "true");
      const target = tab.dataset.view;
      document.querySelectorAll(".stage-view").forEach((v) => {
        v.hidden = v.id !== target;
      });
    });
  });

  $("hero-avg").textContent = p.reviews.average.toFixed(1);
  $("hero-count").textContent = `(${p.reviews.count.toLocaleString("en-IN")} reviews)`;
  $("name").textContent = p.name;
  $("tagline").textContent = p.tagline;

  const perBottle = Math.round(p.price / p.pack.count);

  const syncPricing = () => {
    const totalPrice = p.price * selectedPacks;
    const totalMrp = p.mrp * selectedPacks;
    const totalSave = totalMrp - totalPrice;
    const pct = Math.round((totalSave / totalMrp) * 100);
    const bottles = p.pack.count * selectedPacks;

    $("price").textContent = rupees(totalPrice);
    $("mrp").textContent = rupees(totalMrp);
    $("mrp").setAttribute("aria-label", "MRP " + rupees(totalMrp));
    $("save").textContent = `Save ${rupees(totalSave)} (${pct}% off)`;
    $("unit").textContent = `${bottles} bottles of ${p.pack.size} · ${rupees(perBottle)} / bottle`;
    $("cta").textContent = `Add ${selectedPacks}× ${p.pack.count}-Pack to bag · ${rupees(totalPrice)}`;
    $("bar-price").textContent = rupees(totalPrice);
    $("bar-name").textContent = `${p.label} · ${bottles} bottles`;
  };

  // Pack quantity selector (1x, 2x, 3x). Price and bottle count sit on separate lines.
  const packDefs = [1, 2, 3].map((n) => ({
    count: n,
    title: `${n}× ${p.pack.count}-Pack`,
    price: rupees(p.price * n),
    sub: `${p.pack.count * n} bottles`,
  }));
  for (const opt of packDefs) {
    const btn = el("button", "pack-card" + (opt.count === 1 ? " is-selected" : ""));
    btn.type = "button";
    btn.setAttribute("role", "radio");
    btn.setAttribute("aria-checked", opt.count === 1 ? "true" : "false");
    btn.append(el("strong", null, opt.title), el("span", null, opt.price), el("span", null, opt.sub));
    btn.onclick = () => {
      selectedPacks = opt.count;
      document.querySelectorAll(".pack-card").forEach((c) => {
        c.classList.remove("is-selected");
        c.setAttribute("aria-checked", "false");
      });
      btn.classList.add("is-selected");
      btn.setAttribute("aria-checked", "true");
      syncPricing();
    };
    $("pack-options").append(btn);
  }
  syncPricing();

  for (const prof of p.profile || []) {
    const li = el("li", "meter-row");
    const head = el("div", "meter-head");
    head.append(el("strong", null, prof.label), el("span", null, prof.value));
    const track = el("div", "meter-track");
    const fill = el("div", "meter-fill");
    fill.style.width = `${Math.max(6, Math.min(100, Number(prof.level) || 50))}%`;
    track.append(fill);
    li.append(head, track);
    $("profile").append(li);
  }

  for (const b of p.benefits) {
    const li = el("li");
    const textWrap = el("div");
    textWrap.append(el("strong", null, b.title), el("p", null, b.text));
    li.append(textWrap);
    $("benefits").append(li);
  }

  p.serve.forEach((s, idx) => {
    const li = el("li", "serve-card");
    const head = el("div", "serve-head");
    head.append(el("span", "serve-num", `0${idx + 1}`), el("span", "mono-tag", s.tag || "Step"));
    li.append(head, el("strong", null, s.title), el("p", null, s.text));
    $("serve").append(li);
  });

  $("ingredients").textContent = p.ingredients;
  $("allergens").textContent = p.allergens;
  for (const sp of p.specs || []) {
    const row = el("div", "spec-row");
    row.append(el("dt", null, sp.label), el("dd", null, sp.value));
    $("specs").append(row);
  }

  for (const f of p.faqs) {
    const d = el("details");
    d.append(el("summary", null, f.q), el("p", null, f.a));
    $("faqs").append(d);
  }

  const r = p.reviews;
  $("rsum").append(
    el("span", "avg", r.average.toFixed(1)),
    stars(Math.round(r.average), r.average + " out of 5 stars"),
    el("span", "muted", `${r.count.toLocaleString("en-IN")} ratings`)
  );
  $("recommend-line").textContent = `${r.recommendPct || 95}% of buyers would order again`;

  for (const row of r.breakdown || []) {
    const barRow = el("div", "bar-row");
    const track = el("div", "bar-track");
    const fill = el("div", "bar-fill");
    fill.style.width = `${Math.max(0, Math.min(100, Number(row.pct) || 0))}%`;
    track.append(fill);
    barRow.append(el("span", null, `${row.stars}★`), track, el("span", "muted", `${row.pct}%`));
    $("rbreakdown").append(barRow);
  }

  renderReviewsList(r.items, "all");
  $("review-filters").querySelectorAll(".filter-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      $("review-filters").querySelectorAll(".filter-pill").forEach((x) => x.classList.remove("is-active"));
      pill.classList.add("is-active");
      renderReviewsList(r.items, pill.dataset.stars);
    });
  });

  // Sticky mobile buy bar appears when the main CTA leaves the viewport.
  const bar = $("buybar");
  new IntersectionObserver(([e]) => {
    bar.classList.toggle("show", !e.isIntersecting);
    bar.inert = e.isIntersecting;
  }).observe($("cta"));
}

async function renderNavAndRelated(p) {
  const loaded = [p];
  for (const s of p.related || []) {
    try {
      loaded.push(await getJSON(`data/${s}.json`));
    } catch { /* ignore missing related product */ }
  }
  loaded.sort((a, b) => a.slug.localeCompare(b.slug));

  // Header flavour switcher
  const switcher = $("switcher");
  switcher.replaceChildren();
  for (const item of loaded) {
    const pill = el("a", "switch-pill", item.label);
    pill.href = productHref(item.slug);
    if (item.slug === p.slug) pill.setAttribute("aria-current", "page");
    switcher.append(pill);
  }

  // Buy-box flavour cards
  const buyFlavours = $("buy-flavours");
  buyFlavours.replaceChildren();
  for (const item of loaded) {
    const card = el("a", "flavour-card" + (item.slug === p.slug ? " is-selected" : ""));
    card.href = productHref(item.slug);
    const dot = el("span", "swatch-dot");
    dot.style.background = item.theme?.swatch || "#185A4B";
    const meta = el("div");
    meta.append(el("strong", null, item.label), el("span", null, `${rupees(item.price)} / 6-pack`));
    card.append(dot, meta);
    buyFlavours.append(card);
  }

  // Footer shop links
  const footerList = $("footer-products");
  footerList.replaceChildren();
  for (const item of loaded) {
    const li = el("li");
    const a = el("a", null, `${item.shortName || item.name} (${rupees(item.price)})`);
    a.href = productHref(item.slug);
    li.append(a);
    footerList.append(li);
  }

  // Bottom cross-sell banner
  const nav = $("more");
  nav.replaceChildren();
  const others = loaded.filter((item) => item.slug !== p.slug);
  for (const other of others) {
    const card = el("a", "more-card");
    card.href = productHref(other.slug);
    const left = el("div");
    left.append(
      el("span", "mono-kicker", "Explore Another Flavour"),
      el("strong", null, `${other.name} · ${rupees(other.price)}`)
    );
    card.append(left, el("span", "more-btn", `Switch to ${other.label} →`));
    nav.append(card);
  }
}

/* ---------- Global events ---------- */

document.addEventListener("click", (e) => {
  const b = e.target.closest(".cta");
  if (!b || b.id === "checkout-btn" || !activeProduct) return;
  addToBag(activeProduct, selectedPacks);
});

$("bag-btn").addEventListener("click", openDrawer);
$("drawer-close").addEventListener("click", closeDrawer);
$("drawer-backdrop").addEventListener("click", closeDrawer);
$("checkout-btn").addEventListener("click", () => {
  $("checkout-note").textContent = "Demo storefront: checkout is disabled in this assignment preview.";
  $("checkout-note").hidden = false;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("cart-drawer").hidden) closeDrawer();
});

(async function main() {
  initOffer();
  updateBagUI();
  try {
    const p = await getJSON(`data/${slug}.json`);
    renderProduct(p);
    renderNavAndRelated(p);
  } catch (err) {
    console.error(err);
    $("app").replaceChildren(
      el("p", "shell pad loading-box", "This product could not be loaded."),
      el("p", "shell pad muted", `Check that data/${slug}.json exists. If you opened index.html straight from files, run: python -m http.server 8000`)
    );
  }
})();