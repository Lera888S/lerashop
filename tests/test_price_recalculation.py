"""Regression tests for the VALERIA SHOES minimum-price recalculation feature."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from web_app import Product, User, create_app, db


class PriceRecalculationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.environment = patch.dict(os.environ, {
            "ADMIN_EMAIL": "admin@example.test",
            "ADMIN_PASSWORD": "TestAdminPassword123!",
            "DATABASE_URL": "",
        })
        cls.environment.start()
        cls.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "unit-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        })
        cls.app_context = cls.app.app_context()
        cls.app_context.push()

    @classmethod
    def tearDownClass(cls) -> None:
        db.session.remove()
        db.drop_all()
        cls.app_context.pop()
        cls.environment.stop()

    def setUp(self) -> None:
        db.session.remove()
        db.drop_all()
        db.create_all()
        self.admin = User(
            name="Test Admin",
            email="admin@example.test",
            password_hash="test-hash",
            role="admin",
        )
        db.session.add(self.admin)
        db.session.commit()
        self.client = self.app.test_client()
        self.csrf = "unit-test-csrf-token"

    def add_product(self, name: str, price: int, old_price: int = 0, active: bool = True) -> Product:
        product = Product(
            name=name,
            brand="Test",
            category="Кроссовки",
            price=price,
            old_price=old_price,
            stock=5,
            sizes="38,39,40",
            color="Чёрный",
            season="Демисезон",
            description="Тестовый товар",
            photo="classic-black.jpg",
            active=active,
        )
        db.session.add(product)
        db.session.commit()
        return product

    def authorize_admin(self) -> None:
        with self.client.session_transaction() as session:
            session["_csrf_token"] = self.csrf
            session["admin_user_id"] = self.admin.id

    def request_headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf}

    def test_recalculation_endpoints_require_admin(self) -> None:
        with self.client.session_transaction() as session:
            session["_csrf_token"] = self.csrf

        response = self.client.post(
            "/api/admin/products/prices-floor",
            json={"minimum_price": 500},
            headers=self.request_headers(),
        )
        self.assertEqual(response.status_code, 401)

    def test_preview_lists_only_products_below_floor(self) -> None:
        self.add_product("Cheap 100", 100)
        self.add_product("Hidden 150", 150, active=False)
        self.add_product("Cheap 200", 200)
        self.add_product("Equal 500", 500)
        self.add_product("Expensive 700", 700)
        self.authorize_admin()

        response = self.client.post(
            "/api/admin/products/price-floor-preview",
            json={"minimum_price": 500},
            headers=self.request_headers(),
        )

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["count"], 3)
        self.assertEqual([item["price"] for item in result["examples"]], [100, 150, 200])
        self.assertEqual(result["minimum_price"], 500)

    def test_recalculation_changes_only_prices_below_floor(self) -> None:
        products = {
            "cheap": self.add_product("Cheap", 100, old_price=800),
            "mid": self.add_product("Mid", 200, old_price=900),
            "equal": self.add_product("Equal", 500, old_price=1000),
            "expensive": self.add_product("Expensive", 700, old_price=1200),
            "hidden": self.add_product("Hidden", 150, old_price=600, active=False),
        }
        self.authorize_admin()

        response = self.client.post(
            "/api/admin/products/prices-floor",
            json={"minimum_price": 500},
            headers=self.request_headers(),
        )

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertTrue(result["ok"])
        self.assertEqual(result["changed"], 3)
        self.assertIn("Обновлено товаров: 3", result["message"])

        db.session.expire_all()
        self.assertEqual(db.session.get(Product, products["cheap"].id).price, 500)
        self.assertEqual(db.session.get(Product, products["mid"].id).price, 500)
        self.assertEqual(db.session.get(Product, products["equal"].id).price, 500)
        self.assertEqual(db.session.get(Product, products["expensive"].id).price, 700)
        self.assertEqual(db.session.get(Product, products["hidden"].id).price, 500)
        # old_price is historical/display data and must not be overwritten.
        self.assertEqual(db.session.get(Product, products["cheap"].id).old_price, 800)
        self.assertEqual(db.session.get(Product, products["hidden"].id).old_price, 600)

    def test_separate_min_and_result(self) -> None:
        ids = [self.add_product(f"P{p}", p).id for p in (100, 200, 250, 300, 1100)]
        self.authorize_admin()

        response = self.client.post(
            "/api/admin/products/prices-floor",
            json={"minimum_price": 250, "result_price": 500},
            headers=self.request_headers(),
        )

        self.assertEqual(response.get_json()["changed"], 2)
        db.session.expire_all()
        self.assertEqual([db.session.get(Product, i).price for i in ids], [500, 500, 250, 300, 1100])

    def test_invalid_minimum_price_is_rejected(self) -> None:
        self.authorize_admin()
        for invalid_value in (0, -10, "abc", "500.5", 500.5, True):
            with self.subTest(value=invalid_value):
                response = self.client.post(
                    "/api/admin/products/prices-floor",
                    json={"minimum_price": invalid_value},
                    headers=self.request_headers(),
                )
                self.assertEqual(response.status_code, 400)

    def test_noop_when_every_price_is_already_at_or_above_floor(self) -> None:
        self.add_product("At floor", 500)
        self.add_product("Above floor", 900)
        self.authorize_admin()

        response = self.client.post(
            "/api/admin/products/prices-floor",
            json={"minimum_price": 500},
            headers=self.request_headers(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["changed"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
