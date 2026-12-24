(() => {
  const searchInput = document.getElementById('item-search');
  const filterChips = Array.from(document.querySelectorAll('.filter-chip'));
  const itemCards = Array.from(document.querySelectorAll('.item-card'));
  const statusEl = document.getElementById('guide-results-status');
  const emptyStateEl = document.getElementById('guide-empty-state');
  const resetBtn = document.getElementById('btn-reset-filters');

  if (!searchInput || filterChips.length === 0 || itemCards.length === 0) {
    return;
  }

  let activeCategory = 'all';

  function applyFilters() {
    const query = searchInput.value.trim().toLowerCase();
    let visibleCount = 0;

    for (const card of itemCards) {
      const category = card.dataset.category || '';
      const haystack = card.dataset.search || '';
      const matchesCategory = activeCategory === 'all' || category === activeCategory;
      const matchesQuery = !query || haystack.includes(query);
      const visible = matchesCategory && matchesQuery;
      card.hidden = !visible;
      if (visible) visibleCount += 1;
    }

    if (statusEl) {
      statusEl.textContent = `Mostrando ${visibleCount} de ${itemCards.length} objetos`;
    }
    if (emptyStateEl) {
      emptyStateEl.hidden = visibleCount > 0;
    }
  }

  function setCategory(nextCategory) {
    activeCategory = nextCategory;
    for (const chip of filterChips) {
      const isSelected = (chip.dataset.filter || 'all') === activeCategory;
      chip.classList.toggle('active', isSelected);
      chip.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
    }
    applyFilters();
  }

  for (const chip of filterChips) {
    chip.addEventListener('click', () => {
      setCategory(chip.dataset.filter || 'all');
    });
  }

  searchInput.addEventListener('input', applyFilters);

  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      searchInput.value = '';
      setCategory('all');
      searchInput.focus();
    });
  }
})();
