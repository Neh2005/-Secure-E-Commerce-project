document.addEventListener("DOMContentLoaded", () => {
  const input = document.getElementById("searchInput");
  const btn = document.getElementById("searchBtn");

  // create a search results section
  let resultsSection = document.getElementById("search-results");
  if (!resultsSection) {
    resultsSection = document.createElement("section");
    resultsSection.className = "products";
    resultsSection.id = "search-results";
    resultsSection.innerHTML = `<h2>Search Results</h2><div class="product-grid"></div>`;
    const hero = document.querySelector(".hero");
    hero && hero.insertAdjacentElement("afterend", resultsSection);
  }
  const grid = resultsSection.querySelector(".product-grid");

  // Perform an async search request 
  async function runSearch() {
    const q = (input.value || "").trim();
    if (!q) { grid.innerHTML = "<p>Type something to search.</p>"; return; }
    grid.innerHTML = "<p>Searching…</p>";
    try {
      // Call API search endpoint
      const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
      const data = await res.json();
      const items = data.results || [];
      if (!items.length) { grid.innerHTML = "<p>No products found.</p>"; return; }

      // Render search results as product cards
      grid.innerHTML = items.map(p => `
        <div class="product-card">
          <a href="${p.detail_url}" class="product-link">
            <img src="${p.image_url}" alt="${p.title}">
            <h3>${p.title}</h3>
          </a>
          <p>£${p.price.toFixed(2)}</p>
          <a href="${p.detail_url}" class="btn-primary" style="display:inline-block;text-decoration:none;text-align:center;">View</a>
        </div>
      `).join("");
    } catch (e) {
      console.error(e);
      grid.innerHTML = "<p>Something went wrong. Please try again.</p>";
    }
  }
  // Search icon click triggers search functionality
  btn && btn.addEventListener("click", runSearch);
  input && input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); runSearch(); }
  });
});

// Makes search requests and log results
async function searchProducts(query) {
  const res = await fetch(`/products/search?q=${encodeURIComponent(query)}`, {
    headers: { 'Accept': 'application/json' }
  });

  if (!res.ok) {
    console.error('Search failed', res.status);
    return { items: [] };
  }

  const data = await res.json();
  console.log('Search results:', data.items);
  //Render  search items to the DOM
}
