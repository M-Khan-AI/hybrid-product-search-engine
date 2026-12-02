/* VoltMart Search front-end — vanilla JS */
const API_BASE_URL = "http://127.0.0.1:8000";
const SEARCH_PATH  = "/search";
const QUERY_PARAM  = "q";       // e.g. /search?q=bluetooth+speaker
const TOP_K_PARAM  = "top_k";   // set to null if your API has no such param
const TOP_K        = 12;
const TIMEOUT_MS   = 15000;
// =================================================================

const form      = document.getElementById("search-form");
const input     = document.getElementById("query");
const button    = document.getElementById("search-btn");
const spinner   = document.getElementById("spinner");
const resultsEl = document.getElementById("results");
const summaryEl = document.getElementById("summary");
const emptyEl   = document.getElementById("empty");
const banner    = document.getElementById("error-banner");
const errorText = document.getElementById("error-text");
const errorClose = document.getElementById("error-close");

const PLACEHOLDER_IMG =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300">' +
    '<rect width="100%" height="100%" fill="#eceff4"/>' +
    '<text x="50%" y="50%" fill="#8b95a7" font-family="sans-serif" font-size="18" ' +
    'text-anchor="middle" dominant-baseline="middle">No image</text></svg>'
  );

let currentController = null;

form.addEventListener("submit", (event) => {
  event.preventDefault(); // no page reload
  const query = input.value.trim();
  if (query.length < 2) {
    showError("Enter at least 2 characters to search.");
    return;
  }
  runSearch(query);
});

errorClose.addEventListener("click", hideError);

// Example-search chips
document.getElementById("chips").addEventListener("click", (event) => {
  const chip = event.target.closest(".chip");
  if (!chip) return;
  input.value = chip.dataset.q;
  runSearch(chip.dataset.q);
});

async function runSearch(query) {
  // Cancel any request still in flight
  if (currentController) currentController.abort();
  currentController = new AbortController();
  const controller = currentController;
  const timer = setTimeout(() => controller.abort("timeout"), TIMEOUT_MS);

  hideError();
  setLoading(true);
  resultsEl.replaceChildren();
  summaryEl.textContent = "";
  emptyEl.hidden = true;

  try {
    const url = new URL(SEARCH_PATH, API_BASE_URL + "/");
    url.searchParams.set(QUERY_PARAM, query);
    if (TOP_K_PARAM) url.searchParams.set(TOP_K_PARAM, TOP_K);

    const response = await fetch(url, {
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });

    if (!response.ok) {
      throw await buildHttpError(response);
    }

    const data = await response.json();
    const items = normalizeResults(data);
    renderResults(items.filter((item) => matchesAllQueryWords(item, query)), query);
  } catch (err) {
    if (controller !== currentController) return; // a newer search replaced this one
    showError(describeError(err, controller));
    emptyEl.hidden = false;
    emptyEl.textContent = "No results to show.";
  } finally {
    clearTimeout(timer);
    if (controller === currentController) setLoading(false);
  }
}

/* ---------- Response handling ---------- */

// Accepts either a bare array or an object like { results: [...] }
function normalizeResults(data) {
  const list = Array.isArray(data)
    ? data
    : data.results || data.products || data.items || data.hits || [];

  return list.map((item, i) => ({
    id: item.id ?? item.product_id ?? i,
    name: item.name ?? item.title ?? item.product_name ?? "Unnamed product",
    image: item.image_url ?? item.image ?? item.thumbnail ?? item.img ?? "",
    score: Number(item.score ?? item.relevance_score ?? item.similarity ?? item.relevance ?? NaN),
    description: item.description ?? "",
    brand: item.brand ?? "",
    category: item.category ?? "",
    price: item.price ?? null,
    rating: item.rating ?? null,
    searchText: [item.title, item.name, item.product_name, item.description, item.brand, item.category]
      .filter(Boolean)
      .join(" "),
  }));
}

function matchesAllQueryWords(item, query) {
  const queryWords = tokenizeSearchText(query);
  if (queryWords.length === 0) return false;

  const productWords = new Set(tokenizeSearchText(item.searchText));
  return queryWords.every((word) => productWords.has(word));
}

function tokenizeSearchText(text) {
  return String(text ?? "")
    .normalize("NFKC")
    .toLowerCase()
    .match(/[\p{L}\p{N}]+/gu) || [];
}

async function buildHttpError(response) {
  let detail = "";
  try {
    const body = await response.json();
    // FastAPI uses { detail: "..." } or { detail: [ {msg: "..."} ] }
    if (typeof body.detail === "string") detail = body.detail;
    else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg).join("; ");
    else if (body.message) detail = body.message;
  } catch (_) { /* body was not JSON */ }

  const error = new Error(detail);
  error.status = response.status;
  return error;
}

function describeError(err, controller) {
  if (controller.signal.aborted && controller.signal.reason === "timeout") {
    return "The search took too long to respond. Try again in a moment.";
  }
  if (typeof err.status === "number") {
    if (err.status === 404) return "Search endpoint not found (404). Check the API address in app.js.";
    if (err.status === 422) return `The search query was not accepted (422). ${err.message}`.trim();
    if (err.status >= 500) return `The search server had a problem (${err.status}). Try again shortly.`;
    return `The request was rejected (${err.status}). ${err.message}`.trim();
  }
  // fetch() throws TypeError on network failure, CORS block, or mixed content
  return "Could not reach the search server. Check your connection, and make sure the API allows this site (CORS) and uses HTTPS.";
}

/* ---------- Rendering ---------- */

function renderResults(items, query) {
  if (items.length === 0) {
    summaryEl.textContent = "";
    emptyEl.hidden = false;
    emptyEl.textContent = "Product not found.";
    return;
  }

  const sorted = [...items].sort((a, b) => (b.score || 0) - (a.score || 0));
  summaryEl.textContent = `${sorted.length} result${sorted.length === 1 ? "" : "s"} for “${query}”`;

  const fragment = document.createDocumentFragment();
  sorted.forEach((item, index) => fragment.appendChild(buildCard(item, index)));
  resultsEl.replaceChildren(fragment);
}

function buildCard(item, index) {
  const card = el("article", "card");

  if (index === 0) {
    const badge = el("span", "badge");
    badge.textContent = "Best match";
    card.appendChild(badge);
  }

  const imgWrap = el("div", "card-img");
  const img = document.createElement("img");
  img.src = resolveImageUrl(item.image) || PLACEHOLDER_IMG;
  img.alt = item.name;
  img.loading = "lazy";
  img.addEventListener("error", () => { img.src = PLACEHOLDER_IMG; }, { once: true });
  imgWrap.appendChild(img);

  const body = el("div", "card-body");
  const title = el("h2", "card-name");
  title.textContent = item.name;
  body.appendChild(title);

  if (item.description) {
    const description = el("p", "card-description");
    description.textContent = item.description;
    body.appendChild(description);
  }

  const details = [];
  if (item.brand) details.push(["Brand", item.brand]);
  if (item.category) details.push(["Category", item.category]);
  const price = Number(item.price);
  if (item.price != null && Number.isFinite(price)) {
    details.push(["Price", price.toFixed(2)]);
  }
  const rating = Number(item.rating);
  if (item.rating != null && Number.isFinite(rating)) {
    details.push(["Rating", `${rating.toFixed(1)} / 5`]);
  }

  if (details.length > 0) {
    const detailList = el("dl", "card-details");
    details.forEach(([label, value]) => {
      const row = el("div", "card-detail");
      const term = el("dt");
      term.textContent = label;
      const detail = el("dd");
      detail.textContent = value;
      row.append(term, detail);
      detailList.appendChild(row);
    });
    body.appendChild(detailList);
  }

  if (!Number.isNaN(item.score)) {
    const score = el("div", "score");
    const row = el("div", "score-row");
    const label = el("span");
    label.textContent = "Relevance";
    const num = el("span", "score-num");
    num.textContent = item.score.toFixed(2);
    row.append(label, num);

    const bar = el("div", "score-bar");
    const fill = document.createElement("i");
    // Scores are assumed to be 0–1 (cosine similarity). Clamp for the bar only.
    fill.style.width = `${Math.max(0, Math.min(1, item.score)) * 100}%`;
    bar.appendChild(fill);

    score.append(row, bar);
    body.appendChild(score);
  }

  card.append(imgWrap, body);
  return card;
}

function resolveImageUrl(value) {
  if (!value) return "";

  const image = String(value).trim();
  if (/^(https?:|data:|blob:|\/\/)/i.test(image)) {
    return new URL(image, document.baseURI).href;
  }

  const normalized = image.replace(/\\/g, "/");
  const staticPathIndex = normalized.toLowerCase().lastIndexOf("/static/images/");
  const relativePath = staticPathIndex >= 0
    ? normalized.slice(staticPathIndex + 1)
    : normalized.replace(/^\/+/, "");

  return new URL(relativePath, document.baseURI).href;
}

/* ---------- UI helpers ---------- */

function el(tag, className) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  return node;
}

function setLoading(isLoading) {
  spinner.hidden = !isLoading;
  button.disabled = isLoading;
  resultsEl.setAttribute("aria-busy", String(isLoading));
}

function showError(message) {
  errorText.textContent = message;
  banner.hidden = false;
}

function hideError() {
  banner.hidden = true;
  errorText.textContent = "";
}