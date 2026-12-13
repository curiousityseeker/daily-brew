"use strict";
/* Reads data/<slug>.json and config/offers.json, fills the <template> in index.html.
   All text is inserted with textContent (never innerHTML), so content from a JSON file or CMS cannot inject markup. */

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

/* ---------- Offer banner ---------- */

// ?now=2026-12-20 lets you preview the banner on another date. Real visitors use the real clock.
function currentTime() {
  const raw = params.get("now");
  const t = raw ? new Date(raw) : null;
  return t && !isNaN(t) ? t : new Date();
}

// An offer is live when start <= now <= end and it applies to this product.
// A missing or invalid date makes the comparison false, so a broken offer hides instead of showing.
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
      navigator.clipboard?.writeText(o.code).then(() => { btn.textContent = "Copied"; setTimeout(() => (btn.textContent = o.code), 1500); }, () => {});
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
    setInterval(() => renderOffer($("offer"), offers), 60000); // hides itself if the end time passes while the page is open
  } catch (err) {
    console.warn("Offer banner skipped:", err.message); // a broken offer file must never break the product page
  }
}

/* ---------- Product page ---------- */

function stars(n, label) {
  const s = el("span", "stars", "★".repeat(n) + "☆".repeat(5 - n));
  s.setAttribute("role", "img");
  s.setAttribute("aria-label", label || n + " out of 5 stars");
  return s;
}

function renderProduct(p) {
  for (const [k, v] of Object.entries(p.theme || {})) document.documentElement.style.setProperty("--" + k, v);
  document.title = p.name + " | Daily Brew";
  document.querySelector('meta[name="description"]').content = p.description || p.tagline;
  $("app").replaceChildren($("tpl").content.cloneNode(true));

  $("label").textContent = p.label;
  $("label").setAttribute("font-size", Math.min(15, 56 / (p.label.length * 0.58))); // longer names shrink to fit the bottle label
  $("bottle-size").textContent = p.pack.size;
  $("name").textContent = p.name;
  $("tagline").textContent = p.tagline;

  // Discount and per-bottle price are calculated from price, mrp and pack size, never typed in.
  const save = p.mrp - p.price;
  const pct = Math.round((save / p.mrp) * 100);
  const perBottle = Math.round(p.price / p.pack.count);
  $("price").textContent = rupees(p.price);
  $("mrp").textContent = rupees(p.mrp);
  $("mrp").setAttribute("aria-label", "MRP " + rupees(p.mrp));
  $("save").textContent = `Save ${rupees(save)} (${pct}% off)`;
  $("unit").textContent = `${p.pack.count} bottles of ${p.pack.size}, about ${rupees(perBottle)} a bottle`;
  $("bar-price").textContent = rupees(p.price);
  $("bar-name").textContent = p.label + " · " + p.pack.count + " pack";

  for (const b of p.benefits) {
    const li = el("li");
    li.append(el("strong", null, b.title), el("p", null, b.text));
    $("benefits").append(li);
  }
  for (const s of p.serve) $("serve").append(el("li", null, s));
  $("ingredients").textContent = p.ingredients;
  $("allergens").textContent = p.allergens;

  for (const f of p.faqs) {
    const d = el("details");
    d.append(el("summary", null, f.q), el("p", null, f.a));
    $("faqs").append(d);
  }

  const r = p.reviews;
  $("rsum").append(el("span", "avg", r.average.toFixed(1)), stars(Math.round(r.average), r.average + " out of 5 stars"),
    el("span", "muted", r.count.toLocaleString("en-IN") + " ratings"));
  for (const x of r.items) {
    const li = el("li");
    li.append(stars(x.stars), el("p", null, x.text), el("p", "rev-meta", x.name + ", " + x.city));
    $("reviews").append(li);
  }

  // Sticky buy bar on phones: appears once the main button scrolls out of view.
  const bar = $("buybar");
  new IntersectionObserver(([e]) => {
    bar.classList.toggle("show", !e.isIntersecting);
    bar.inert = e.isIntersecting;
  }).observe($("cta"));
}

async function renderMore(p) {
  const nav = $("more");
  for (const s of p.related || []) {
    try {
      const other = await getJSON(`data/${s}.json`);
      const next = new URLSearchParams(params);
      next.set("product", s);
      const a = el("a", null, other.name);
      a.href = "?" + next;
      nav.append(el("span", null, "Also from Daily Brew: "), a);
    } catch (err) { /* a missing related product just means no link */ }
  }
}

document.addEventListener("click", (e) => {
  const b = e.target.closest(".cta");
  if (!b) return;
  const old = b.textContent;
  b.textContent = "Added to cart";
  setTimeout(() => (b.textContent = old), 1600);
});

(async function main() {
  initOffer();
  try {
    const p = await getJSON(`data/${slug}.json`);
    renderProduct(p);
    renderMore(p);
  } catch (err) {
    console.error(err);
    $("app").replaceChildren(
      el("p", "pad", "This product could not be loaded."),
      el("p", "muted pad", `Check that data/${slug}.json exists. If you opened index.html straight from your files, start a local server instead: python -m http.server 8000`));
  }
})();
