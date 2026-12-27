(() => {
  'use strict';
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const csrf = $('meta[name="csrf-token"]')?.content || '';
  let editingProductId = null;
  let toastTimer = null;
  const money = (value) => `${new Intl.NumberFormat('ru-RU').format(Number(value) || 0)} ₽`;
  const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

  async function api(path, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const headers = { Accept: 'application/json', ...(options.headers || {}) };
    if (options.body !== undefined) headers['Content-Type'] = 'application/json';
    if (['POST', 'PATCH', 'PUT', 'DELETE'].includes(method)) headers['X-CSRF-Token'] = csrf;
    const response = await fetch(path, { ...options, method, headers, credentials: 'same-origin' });
    let data = {};
    try { data = await response.json(); } catch { /* response might be HTML */ }
    if (response.status === 401) { window.location.assign('/admin'); throw new Error('Войди в администраторскую панель.'); }
    if (!response.ok) throw new Error(data.error || `Ошибка ${response.status}`);
    return data;
  }

  function toast(message, error = false) {
    const node = $('#admin-toast');
    node.textContent = message;
    node.classList.toggle('error', error);
    node.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => node.classList.remove('show'), 3500);
  }

  async function loadProducts() {
    const body = $('#admin-products-body');
    body.innerHTML = '<tr><td colspan="6">Загружаем товары…</td></tr>';
    try {
      const products = await api('/api/admin/products');
      body.innerHTML = products.length ? products.map((p) => `<tr>
        <td><strong>${escapeHtml(p.name)}</strong></td><td>${escapeHtml(p.brand)}</td>
        <td>${money(p.price)}</td><td>${p.stock}</td><td>${p.active ? 'Активен' : 'Скрыт'}</td>
        <td><button class="table-action" type="button" data-edit="${p.id}">Изменить</button> <button class="table-action" type="button" data-hide="${p.id}" ${p.active ? '' : 'disabled'}>Скрыть</button></td></tr>`).join('') : '<tr><td colspan="6">Товаров пока нет.</td></tr>';
      $$('[data-edit]', body).forEach((button) => button.addEventListener('click', () => openProductModal(products.find((p) => p.id === Number(button.dataset.edit)))));
      $$('[data-hide]', body).forEach((button) => button.addEventListener('click', () => hideProduct(Number(button.dataset.hide))));
    } catch (error) {
      body.innerHTML = `<tr><td colspan="6">${escapeHtml(error.message)}</td></tr>`;
    }
  }

  async function loadUsers() {
    const root = $('#admin-users-list');
    root.textContent = 'Загружаем список…';
    try {
      const users = await api('/api/admin/users');
      root.innerHTML = users.length ? users.map((u) => `<div class="admin-user-row"><strong>${escapeHtml(u.name)}</strong><span>${escapeHtml(u.email)}</span><span>${escapeHtml(u.role)}</span></div>`).join('') : 'Пользователей пока нет.';
    } catch (error) { root.textContent = error.message; }
  }

  async function hideProduct(id) {
    if (!confirm('Скрыть этот товар из каталога покупателей?')) return;
    try { await api(`/api/admin/products/${id}`, { method: 'DELETE' }); await loadProducts(); toast('Товар скрыт из каталога.'); }
    catch (error) { toast(error.message, true); }
  }

  async function handlePriceFloor(event) {
    event.preventDefault();
    const floor = Number($('#minimum-price').value);
    const output = $('#price-floor-result');
    if (!Number.isInteger(floor) || floor < 1) { output.textContent = 'Введи целое число больше нуля.'; return; }
    try {
      const preview = await api('/api/admin/products/price-floor-preview', { method: 'POST', body: JSON.stringify({ minimum_price: floor }) });
      if (!preview.count) { output.textContent = `Нет товаров с ценой ниже ${money(floor)}.`; toast('Изменять нечего.'); return; }
      const examples = preview.examples.map((p) => `${p.name}: ${money(p.price)} → ${money(floor)}`).join('\n');
      if (!confirm(`Под перерасчёт попадёт товаров: ${preview.count}.\n\n${examples}${preview.count > preview.examples.length ? '\n…' : ''}\n\nПересчитать цены: установить ${money(floor)} всем товарам дешевле этой суммы?`)) return;
      const result = await api('/api/admin/products/prices-floor', { method: 'POST', body: JSON.stringify({ minimum_price: floor }) });
      output.textContent = result.message;
      toast(result.message);
      await loadProducts();
    } catch (error) { output.textContent = error.message; toast(error.message, true); }
  }


  async function randomizePrices() {
    const button = $('#randomize-prices');
    if (!confirm('Для всех товаров будет выбран случайный множитель от 0,50× до 5,00×. Продолжить?')) return;
    button.disabled = true;
    try {
      const result = await api('/api/admin/products/randomize-prices', { method: 'POST', body: JSON.stringify({}) });
      toast(`Цены изменены. Множитель: ${result.multiplier}×. Товаров: ${result.changed}.`);
      await loadProducts();
    } catch (error) { toast(error.message, true); }
    finally { button.disabled = false; }
  }

  function openProductModal(product = null) {
    editingProductId = product?.id ?? null;
    const form = $('#product-form');
    form.reset();
    $('#product-modal-title').textContent = product ? 'Изменить товар' : 'Новый товар';
    if (product) {
      Object.entries(product).forEach(([key, value]) => {
        const input = form.elements.namedItem(key);
        if (input) input.value = value ?? '';
      });
    } else {
      form.elements.namedItem('brand').value = 'Другое';
      form.elements.namedItem('sizes').value = '36,37,38,39,40,41,42';
      form.elements.namedItem('color').value = 'Белый';
      form.elements.namedItem('season').value = 'Демисезон';
      form.elements.namedItem('photo').value = 'court-white.jpg';
    }
    $('#product-modal').showModal();
  }

  async function saveProduct(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form).entries());
    for (const field of ['price', 'old_price', 'stock']) data[field] = Number(data[field] || 0);
    try {
      if (editingProductId) await api(`/api/admin/products/${editingProductId}`, { method: 'PATCH', body: JSON.stringify(data) });
      else await api('/api/admin/products', { method: 'POST', body: JSON.stringify(data) });
      $('#product-modal').close();
      await loadProducts();
      toast('Товар сохранён.');
    } catch (error) { toast(error.message, true); }
  }

  function init() {
    $('#price-floor-form').addEventListener('submit', handlePriceFloor);
    $('#product-form').addEventListener('submit', saveProduct);
    $('#add-product-button').addEventListener('click', () => openProductModal());
    $('#cancel-product').addEventListener('click', () => $('#product-modal').close());
    $('#refresh-products').addEventListener('click', loadProducts);
    $('#randomize-prices').addEventListener('click', randomizePrices);
    $('#load-users-button').addEventListener('click', loadUsers);
    loadProducts();
  }
  document.addEventListener('DOMContentLoaded', init);
})();
