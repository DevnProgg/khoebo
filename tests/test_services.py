import uuid
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models.inventory import StockMovement


def create_business(client: TestClient, owner: dict, model: str) -> dict:
    response = client.post(
        "/api/v1/businesses",
        json={"name": f"{model.title()} business", "business_model": model},
        headers=owner["headers"],
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_service(
    client: TestClient, business: dict, owner: dict, name: str = "Haircut", unit_price: str = "150.00"
) -> dict:
    response = client.post(
        f"/api/v1/businesses/{business['id']}/services",
        json={"name": name, "unit_price": unit_price},
        headers=owner["headers"],
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_service_business_can_create_and_list_services(client: TestClient, user_factory) -> None:
    owner = user_factory()
    business = create_business(client, owner, "service")

    created = create_service(client, business, owner)

    assert created["name"] == "Haircut"
    assert created["unit_price"] == "150.00"
    assert created["is_active"] is True
    listed = client.get(
        f"/api/v1/businesses/{business['id']}/services", headers=owner["headers"]
    )
    assert listed.status_code == 200, listed.text
    assert [item["name"] for item in listed.json()] == ["Haircut"]


def test_stock_business_cannot_create_service(client: TestClient, user_factory) -> None:
    owner = user_factory()
    business = create_business(client, owner, "stock")

    response = client.post(
        f"/api/v1/businesses/{business['id']}/services",
        json={"name": "Haircut"},
        headers=owner["headers"],
    )

    assert response.status_code == 403


def test_service_business_can_sell_a_service_without_a_product(
    client: TestClient, user_factory
) -> None:
    owner = user_factory()
    business = create_business(client, owner, "service")
    service = create_service(client, business, owner)

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={
            "items": [{"service_id": service["id"], "quantity": 2}],
            "payment_method": "card",
        },
        headers=owner["headers"],
    )

    assert response.status_code == 201, response.text
    sale = response.json()
    assert sale["total"] == "300.00"
    assert sale["items"][0]["service_id"] == service["id"]
    assert sale["items"][0]["product_id"] is None
    assert sale["items"][0]["product_name"] == "Haircut"
    assert sale["items"][0]["unit_cost"] == "0.00"


def test_service_sale_creates_no_stock_movements(
    client: TestClient, user_factory, db_session
) -> None:
    owner = user_factory()
    business = create_business(client, owner, "service")
    service = create_service(client, business, owner)

    client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={
            "items": [{"service_id": service["id"], "quantity": 1}],
            "payment_method": "card",
        },
        headers=owner["headers"],
    )

    assert db_session.scalar(select(func.count()).select_from(StockMovement)) == 0


def test_hybrid_business_can_sell_product_and_service_together(
    client: TestClient, user_factory, product_factory
) -> None:
    owner = user_factory()
    business = create_business(client, owner, "hybrid")
    product = product_factory(business, owner, stock_quantity="10")
    service = create_service(client, business, owner)

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={
            "items": [
                {"product_id": product["id"], "quantity": 1},
                {"service_id": service["id"], "quantity": 2},
            ],
            "payment_method": "card",
        },
        headers=owner["headers"],
    )

    assert response.status_code == 201, response.text
    items = {item["service_id"] is not None: item for item in response.json()["items"]}
    assert items[False]["product_id"] == product["id"]
    assert items[True]["product_name"] == "Haircut"
    remaining = client.get(
        f"/api/v1/businesses/{business['id']}/products/{product['id']}",
        headers=owner["headers"],
    )
    assert remaining.json()["stock_quantity"] == "9.000"


def test_service_business_cannot_sell_products(client: TestClient, user_factory, product_factory) -> None:
    owner = user_factory()
    business = create_business(client, owner, "hybrid")
    product = product_factory(business, owner)
    client.patch(
        f"/api/v1/businesses/{business['id']}",
        json={"business_model": "service"},
        headers=owner["headers"],
    )

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={"items": [{"product_id": product["id"], "quantity": 1}]},
        headers=owner["headers"],
    )

    assert response.status_code == 400


def test_stock_business_cannot_sell_services(client: TestClient, user_factory) -> None:
    owner = user_factory()
    business = create_business(client, owner, "stock")
    service_id = str(uuid.uuid4())

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={"items": [{"service_id": service_id, "quantity": 1}]},
        headers=owner["headers"],
    )

    assert response.status_code == 400


def test_sale_item_requires_exactly_one_reference(client: TestClient, user_factory) -> None:
    owner = user_factory()
    business = create_business(client, owner, "hybrid")
    service = create_service(client, business, owner)

    both = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={
            "items": [
                {"product_id": str(uuid.uuid4()), "service_id": service["id"], "quantity": 1}
            ]
        },
        headers=owner["headers"],
    )
    neither = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={"items": [{"quantity": 1}]},
        headers=owner["headers"],
    )

    assert both.status_code == 422
    assert neither.status_code == 422


def test_refunding_mixed_sale_restores_only_product_stock(
    client: TestClient, user_factory, product_factory
) -> None:
    owner = user_factory()
    business = create_business(client, owner, "hybrid")
    product = product_factory(business, owner, stock_quantity="10")
    service = create_service(client, business, owner)
    sale = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={
            "items": [
                {"product_id": product["id"], "quantity": 2},
                {"service_id": service["id"], "quantity": 1},
            ],
            "payment_method": "card",
        },
        headers=owner["headers"],
    ).json()

    refund = client.post(
        f"/api/v1/businesses/{business['id']}/sales/{sale['id']}/refund",
        headers=owner["headers"],
    )

    assert refund.status_code == 200, refund.text
    restored = client.get(
        f"/api/v1/businesses/{business['id']}/products/{product['id']}",
        headers=owner["headers"],
    )
    assert restored.json()["stock_quantity"] == "10.000"


def test_service_sale_posts_revenue_without_cogs_or_inventory(
    client: TestClient, user_factory
) -> None:
    owner = user_factory()
    business = create_business(client, owner, "service")
    service = create_service(client, business, owner)
    sale = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={
            "items": [{"service_id": service["id"], "quantity": 2}],
            "payment_method": "card",
        },
        headers=owner["headers"],
    ).json()

    trial = client.get(
        f"/api/v1/businesses/{business['id']}/reports/trial-balance?as_of={sale['created_at'][:10]}",
        headers=owner["headers"],
    )
    assert trial.status_code == 200
    report = trial.json()
    assert report["balanced"] is True
    balances = {row["code"]: row for row in report["accounts"]}
    assert Decimal(balances["1000"]["debit"]) == Decimal("300.00")
    assert Decimal(balances["4000"]["credit"]) == Decimal("300.00")
    assert Decimal(balances["5000"]["debit"]) == Decimal("0")
    assert Decimal(balances["1200"]["credit"]) == Decimal("0")


def test_mixed_sale_posts_cogs_only_for_products(
    client: TestClient, user_factory, product_factory
) -> None:
    owner = user_factory()
    business = create_business(client, owner, "hybrid")
    product = product_factory(
        business, owner, unit_price="10.00", cost_price="4.00", stock_quantity="10"
    )
    service = create_service(client, business, owner)
    sale = client.post(
        f"/api/v1/businesses/{business['id']}/sales",
        json={
            "items": [
                {"product_id": product["id"], "quantity": 2},
                {"service_id": service["id"], "quantity": 1},
            ],
            "payment_method": "card",
        },
        headers=owner["headers"],
    ).json()

    trial = client.get(
        f"/api/v1/businesses/{business['id']}/reports/trial-balance?as_of={sale['created_at'][:10]}",
        headers=owner["headers"],
    )
    assert trial.status_code == 200
    report = trial.json()
    assert report["balanced"] is True
    balances = {row["code"]: row for row in report["accounts"]}
    assert Decimal(balances["4000"]["credit"]) == Decimal("170.00")
    assert Decimal(balances["5000"]["debit"]) == Decimal("8.00")
    assert Decimal(balances["1200"]["credit"]) == Decimal("8.00")


def test_service_can_be_updated_and_deactivated(client: TestClient, user_factory) -> None:
    owner = user_factory()
    business = create_business(client, owner, "service")
    service = create_service(client, business, owner)

    updated = client.patch(
        f"/api/v1/businesses/{business['id']}/services/{service['id']}",
        json={"name": "Deep clean", "unit_price": "200.00"},
        headers=owner["headers"],
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Deep clean"
    assert updated.json()["unit_price"] == "200.00"

    deleted = client.delete(
        f"/api/v1/businesses/{business['id']}/services/{service['id']}",
        headers=owner["headers"],
    )
    assert deleted.status_code == 204

    listed = client.get(
        f"/api/v1/businesses/{business['id']}/services", headers=owner["headers"]
    )
    assert listed.json() == []
