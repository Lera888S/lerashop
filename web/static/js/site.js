(() => {
  'use strict';
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const csrf = $('meta[name="csrf-token"]')?.content || '';
  const state = { user: null, products: [], favoriteProducts: [], favorites: new Set(), accountMode: 'login', toastTimer: null };

  const money = (value) => `${new Intl.NumberFormat('ru-RU').format(Number(value) || 0)} ₽`;
  const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const photoUrl = (name) => `/static/images/products/${encodeURIComponent(name || 'court-white.jpg')}`;

  async function api(path, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const headers = { 'Accept': 'application/json', ...(options.headers || {}) };
    if (options.body !== undefined) headers['Content-Type'] = 'application/json';
    if (['POST', 'PATCH', 'PUT', 'DELETE'].includes(method)) headers['X-CSRF-Token'] = csrf;
    const response = await fetch(path, { ...options, method, headers, credentials: 'same-origin' });
    let data;
    try { data = await response.json(); } catch { data = {}; }
    if (!response.ok) throw new Error(data.error || `Ошибка ${response.status}`);
    return data;
  }

  function toast(message, isError = false) {
    const node = $('#toast');
    node.textContent = message;
    node.classList.toggle('error', isError);
    node.classList.add('show');
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => node.classList.remove('show'), 3300);
  }

  function openAccount(mode = 'login') {
    state.accountMode = mode;
    const modal = $('#account-modal');
    $('#account-title').textContent = mode === 'login' ? 'Войти' : 'Создать аккаунт';
    $('#account-submit').textContent = mode === 'login' ? 'Войти' : 'Зарегистрироваться';
    $('#name-field').classList.toggle('hidden', mode !== 'register');
    $('#name-field input').required = mode === 'register';
    $('#account-form [name="password"]').autocomplete = mode === 'login' ? 'current-password' : 'new-password';
    $('#account-switch').innerHTML = mode === 'login'
      ? 'Нет аккаунта? <button type="button" id="switch-account-mode">Зарегистрироваться</button>'
      : 'Уже есть аккаунт? <button type="button" id="switch-account-mode">Войти</button>';
    $('#switch-account-mode').addEventListener('click', () => openAccount(mode === 'login' ? 'register' : 'login'));
    modal.showModal();
  }

  function nav(view) {
    $$('.view').forEach((item) => item.classList.toggle('active', item.id === `view-${view}`));
    $$('.nav-link').forEach((item) => item.classList.toggle('active', item.dataset.viewLink === view));
    $('#hero-block').style.display = view === 'catalog' ? '' : 'none';
    if (view === 'catalog') loadProducts();
    if (view === 'cart') loadCart();
    if (view === 'favorites') loadFavorites();
    if (view === 'orders') loadOrders();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function bindNavigation() {
    $$('[data-view-link]').forEach((button) => button.addEventListener('click', (event) => {
      event.preventDefault();
      const view = button.dataset.viewLink;
      if (view === 'orders' && !state.user) { openAccount('login'); return; }
      if (view === 'favorites' && !state.user) { openAccount('login'); return; }
      nav(view);
    }));
    $('#open-cart').addEventListener('click', () => nav('cart'));
    $('#account-button').addEventListener('click', () => {
      if (!state.user) { openAccount('login'); return; }
      if (confirm(`Вы вошли как ${state.user.name} (${state.user.email}). Выйти из аккаунта?`)) logout();
    });
  }

  async function refreshSession() {
    const data = await api('/api/session');
    state.user = data.user;
    $('#account-button').textContent = state.user ? `${state.user.name.split(' ')[0]} · Выйти` : 'Войти';
    return state.user;
  }

  async function loadProducts() {
    const params = new URLSearchParams({
      q: $('#search-input').value.trim(), brand: $('#brand-filter').value,
      category: $('#category-filter').value, sort: $('#sort-filter').value,
    });
    const grid = $('#product-grid');
    grid.innerHTML = '<div class="empty-state">Загружаем каталог…</div>';
    try {
      state.products = await api(`/api/products?${params}`);
      const brands = [...new Set(state.products.map((product) => product.brand))].sort();
      const select = $('#brand-filter');
      const selected = select.value;
      if (select.options.length <= 1 || !brands.every((brand) => [...select.options].some((opt) => opt.value === brand))) {
        select.innerHTML = '<option>Все бренды</option>' + brands.map((brand) => `<option value="${escapeHtml(brand)}">${escapeHtml(brand)}</option>`).join('');
        if ([...select.options].some((opt) => opt.value === selected)) select.value = selected;
      }
      $('#result-count').textContent = `Найдено моделей: ${state.products.length}`;
      grid.innerHTML = state.products.length ? state.products.map((product) => productCard(product)).join('') : '<div class="empty-state">По этому запросу ничего не найдено.</div>';
      bindProductCards(grid);
      updateCartCount();
    } catch (error) { grid.innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`; }
  }

  function productCard(product) {
    const saved = state.favorites.has(product.id);
    return `<article class="product-card">
      <div class="product-image"><img loading="lazy" src="${photoUrl(product.photo)}" alt="${escapeHtml(product.name)}">
        <span class="stock-tag ${product.stock <= 0 ? 'out' : ''}">${product.stock > 0 ? `В наличии: ${product.stock}` : 'Нет в наличии'}</span>
        <button class="favorite-button ${saved ? 'saved' : ''}" data-favorite="${product.id}" aria-label="В избранное">${saved ? '♥' : '♡'}</button>
      </div>
      <div class="product-info"><div class="product-brand">${escapeHtml(product.brand)} · ${escapeHtml(product.category)}</div>
        <h3 class="product-title" title="${escapeHtml(product.name)}">${escapeHtml(product.name)}</h3>
        <div class="product-meta"><span>${escapeHtml(product.color)}</span><span>★ ${Number(product.rating).toFixed(1)}</span></div>
        <p class="product-description-preview">${escapeHtml(product.description || 'Описание пока не добавлено.')}</p>
        <button class="product-details-button" type="button" data-details="${product.id}">Подробнее о товаре</button>
        <div class="product-bottom"><span class="product-price">${money(product.price)}</span><button class="add-button" data-add="${product.id}" ${product.stock <= 0 ? 'disabled' : ''} aria-label="Добавить в корзину">＋</button></div>
      </div></article>`;
  }

  function bindProductCards(container) {
    $$('[data-add]', container).forEach((button) => button.addEventListener('click', () => addToCart(Number(button.dataset.add))));
    $$('[data-favorite]', container).forEach((button) => button.addEventListener('click', () => toggleFavorite(Number(button.dataset.favorite))));
    $$('[data-details]', container).forEach((button) => button.addEventListener('click', () => openProductDetails(Number(button.dataset.details))));
  }

  function openProductDetails(productId) {
    const product = [...state.products, ...state.favoriteProducts].find((item) => item.id === productId);
    if (!product) { toast('Не удалось найти информацию о товаре.', true); return; }
    const dialog = $('#product-details-modal');
    $('#product-details-image').src = photoUrl(product.photo);
    $('#product-details-image').alt = product.name || 'Фото товара';
    $('#product-details-brand').textContent = `${product.brand || ''} · ${product.category || ''}`;
    $('#product-details-title').textContent = product.name || 'Товар';
    $('#product-details-price').textContent = money(product.price);
    $('#product-details-description').textContent = product.description?.trim() || 'Описание для этого товара пока не добавлено.';
    $('#product-details-color').textContent = product.color || 'Не указан';
    $('#product-details-season').textContent = product.season || 'Не указан';
    $('#product-details-sizes').textContent = product.sizes || 'Уточняйте наличие';
    $('#product-details-stock').textContent = Number(product.stock) > 0 ? `${product.stock} шт.` : 'Нет в наличии';
    const addButton = $('#product-details-add');
    addButton.disabled = Number(product.stock) <= 0;
    addButton.textContent = Number(product.stock) > 0 ? 'Добавить в корзину' : 'Нет в наличии';
    addButton.onclick = () => addToCart(product.id);
    dialog.showModal();
  }

  async function addToCart(productId) {
    try { await api('/api/cart/add', { method: 'POST', body: JSON.stringify({ product_id: productId, quantity: 1 }) });
      toast('Товар добавлен в корзину.'); await updateCartCount(); }
    catch (error) { toast(error.message, true); }
  }

  async function toggleFavorite(productId) {
    if (!state.user) { openAccount('login'); toast('Войди, чтобы сохранять избранное.'); return; }
    try {
      const result = await api('/api/favorites/toggle', { method: 'POST', body: JSON.stringify({ product_id: productId }) });
      result.added ? state.favorites.add(productId) : state.favorites.delete(productId);
      if ($('#view-catalog').classList.contains('active')) await loadProducts();
      if ($('#view-favorites').classList.contains('active')) await loadFavorites();
      toast(result.added ? 'Добавлено в избранное.' : 'Удалено из избранного.');
    } catch (error) { toast(error.message, true); }
  }

  async function loadFavoriteIds() {
    if (!state.user) { state.favorites = new Set(); return; }
    const rows = await api('/api/favorites');
    state.favorites = new Set(rows.map((row) => row.id));
  }

  async function loadFavorites() {
    if (!state.user) { openAccount('login'); return; }
    const grid = $('#favorites-grid');
    try {
      const products = await api('/api/favorites');
      state.favoriteProducts = products;
      grid.innerHTML = products.length ? products.map(productCard).join('') : '<div class="empty-state">Здесь пока ничего нет. Добавь понравившуюся пару в каталоге.</div>';
      bindProductCards(grid);
    } catch (error) { grid.innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`; }
  }

  async function updateCartCount() {
    try { const cart = await api('/api/cart'); $('#cart-count').textContent = cart.count; }
    catch { $('#cart-count').textContent = '0'; }
  }

  async function loadCart() {
    const root = $('#cart-content');
    try {
      const cart = await api('/api/cart');
      if (!cart.items.length) { root.innerHTML = '<div class="empty-state">Корзина пока пуста. Загляни в каталог и выбери свою пару.</div>'; return; }
      const rows = cart.items.map((row) => `<div class="cart-row"><img src="${photoUrl(row.product.photo)}" alt="${escapeHtml(row.product.name)}"><div><h3>${escapeHtml(row.product.name)}</h3><p>${escapeHtml(row.product.brand)} · ${row.quantity} шт. × ${money(row.product.price)}</p><button class="remove-button" data-remove="${row.product.id}">Убрать</button></div><strong class="cart-price">${money(row.line_total)}</strong></div>`).join('');
      root.innerHTML = `<div class="cart-layout"><div>${rows}</div><aside class="cart-summary"><h3>Твой заказ</h3><div class="summary-line"><span>Товаров</span><span>${cart.count}</span></div><div class="summary-line summary-total"><span>Итого</span><span>${money(cart.total)}</span></div><button class="primary-button full-button" id="checkout-button">Оформить заказ ↗</button></aside></div>`;
      $$('[data-remove]', root).forEach((button) => button.addEventListener('click', () => removeFromCart(Number(button.dataset.remove))));
      $('#checkout-button').addEventListener('click', () => {
        if (!state.user) { openAccount('login'); toast('Войди, чтобы оформить заказ.'); return; }
        $('#checkout-modal').showModal();
      });
    } catch (error) { root.innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`; }
  }

  async function removeFromCart(productId) {
    try { await api('/api/cart/remove', { method: 'POST', body: JSON.stringify({ product_id: productId }) }); await loadCart(); await updateCartCount(); }
    catch (error) { toast(error.message, true); }
  }

  async function loadOrders() {
    const root = $('#orders-content');
    if (!state.user) { root.innerHTML = '<div class="empty-state">Войди, чтобы увидеть историю заказов.</div>'; return; }
    try {
      const orders = await api('/api/orders');
      root.innerHTML = orders.length ? orders.map((order) => `<article class="order-card"><div><h3>Заказ №${order.id} · ${escapeHtml(order.created_at)}</h3><p>${order.items.map((item) => `${escapeHtml(item.name)} × ${item.quantity}`).join(' · ')}</p><p>${escapeHtml(order.payment_method)}</p></div><div style="text-align:right"><span class="order-status">${escapeHtml(order.status)}</span><h3 style="margin-top:10px">${money(order.total)}</h3></div></article>`).join('') : '<div class="empty-state">Заказов пока нет.</div>';
    } catch (error) { root.innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`; }
  }

  async function logout() {
    try { await api('/api/logout', { method: 'POST', body: '{}' }); state.favorites.clear(); await refreshSession(); toast('Ты вышел из аккаунта.'); nav('catalog'); }
    catch (error) { toast(error.message, true); }
  }

  function bindForms() {
    $('#account-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      const fields = Object.fromEntries(new FormData(event.currentTarget).entries());
      const endpoint = state.accountMode === 'login' ? '/api/login' : '/api/register';
      try {
        await api(endpoint, { method: 'POST', body: JSON.stringify(fields) });
        $('#account-modal').close(); event.currentTarget.reset();
        await refreshSession(); await loadFavoriteIds(); toast('Вход выполнен.');
        nav('catalog');
      } catch (error) { toast(error.message, true); }
    });
    $('#checkout-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(event.currentTarget).entries());
      try {
        const order = await api('/api/checkout', { method: 'POST', body: JSON.stringify(values) });
        $('#checkout-modal').close(); event.currentTarget.reset();
        toast(`Заказ №${order.order_id} оформлен на сумму ${money(order.total)}.`);
        await updateCartCount(); nav('orders');
      } catch (error) { toast(error.message, true); }
    });
    $('#search-input').addEventListener('input', debounce(loadProducts, 250));
    ['brand-filter', 'category-filter', 'sort-filter'].forEach((id) => $(`#${id}`).addEventListener('change', loadProducts));
  }

  function debounce(fn, delay) {
    let timer;
    return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), delay); };
  }

  async function init() {
    bindNavigation(); bindForms();
    try { await refreshSession(); await loadFavoriteIds(); }
    catch (error) { toast(error.message, true); }
    const flashes = $$('#server-flashes [data-kind]');
    flashes.forEach((item) => toast(item.textContent, item.dataset.kind === 'error'));
    await loadProducts(); await updateCartCount();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
