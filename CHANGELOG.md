## 0.7.2
- Вместо кнопки случайной цены: пересчёт с двумя полями «min» и «итог».

## 0.7.1
- Исправлен вход администратора: добавлена рабочая локальная конфигурация .env с известными учетными данными; при каждом локальном запуске аккаунт администратора синхронизируется с этими данными.
- Уточнены инструкции по первому входу.

## 0.7.0
- Добавлена кнопка «🎲 Случайная цена ×» непосредственно рядом с «Обновить» над таблицей товаров в админ-панели.
- По нажатию выбирается один множитель 0,50×–5,00× и применяется ко всем товарам после подтверждения.

# VALERIA SHOES 0.6.6

- Restored the original buyer-facing storefront as the main `/` page with its normal login/registration flow.
- Added a fully separate `/admin` login and product-management dashboard.
- Admin API now requires a separate `admin_user_id` session created through `/admin`; signing in as a normal buyer does not grant editor access.
- Removed the hidden admin editor from the public storefront.
- Moved the embedded Chromium desktop launcher to the storefront server (`run_web.py`) instead of the HR prototype.
- Root `start.bat` now starts the storefront in the app's embedded Chromium window; no system browser is launched.
- `x.txt` stores the replaceable tunnel base URL; `/` is the customer site and `/admin` is the administrator login.
- Added one-time local admin credential generation for first run.
- Preserved the optional HR employee prototype separately under `vie/start_hr.bat`.
- Kept legacy `users.txt` buyer/admin accounts in sync with the web database at startup, so the previous login credentials remain usable after the update.
- Admin credentials are accepted only at `/admin`; admin accounts cannot enter the buyer login flow, and buyer sessions cannot call the editor API.

# Earlier 0.6.5
- Fixed Windows CMD startup parsing in previous batch files.
- Preserved the product minimum-price feature and the embedded Chromium desktop shell.

# VALERIA SHOES 0.6.8

- Обновлено оформление на тёплую натуральную палитру: кремовый, песочный, карамельный и цвет какао.
- Убраны яркие фиолетово-розовые градиенты; фотографии товаров отображаются без режима смешивания.
- На карточках товаров добавлен короткий фрагмент описания и кнопка «Подробнее о товаре».
- В окне товара показываются полное описание, цвет, сезон, размеры, наличие и цена.

# VALERIA SHOES 0.6.7

- Оформлен отдельный сценарий перерасчёта минимальных цен в веб-админке.
- Предварительный просмотр показывает количество и примеры товаров ниже заданной цены.
- Перерасчёт выполняется одним SQL UPDATE; товары с ценой не ниже порога не затрагиваются.
- При ошибке БД выполняется откат транзакции.
- Добавлены автоматические проверки доступа, предварительного просмотра, изменения цен и сохранения старой цены.
