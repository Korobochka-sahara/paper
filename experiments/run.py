import argparse
from decimal import Decimal
from uuid import uuid4

import httpx


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def request(client: httpx.Client, method: str, path: str, status: int, **kwargs):
    response = client.request(method, path, **kwargs)
    expect(response.status_code == status, f"{method} {path}: expected {status}, got {response.status_code}")
    return response.json() if response.content else None


def run(client: httpx.Client) -> None:
    suffix = uuid4().hex[:12]
    credentials = {"email": f"study-{suffix}@example.com", "password": uuid4().hex}
    request(client, "POST", "/auth/register", 201, json={**credentials, "username": "Study"})
    tokens = request(client, "POST", "/auth/login", 200, json=credentials)
    client.headers["Authorization"] = f"Bearer {tokens['access_token']}"

    household = request(client, "POST", "/households", 201, json={"name": "Study"})
    name = f"Молоко {suffix}"
    product = request(client, "POST", "/products", 201, json={
        "name": name, "category": "dairy", "unit": "l",
    })
    product_id = product["id"]
    matches = request(client, "GET", "/products/search", 200, params={"q": name})
    expect(any(row["id"] == product_id for row in matches), "Created product missing from search")

    base = f"/households/{household['id']}"
    inventory = f"{base}/inventory"
    for quantity in ("2", "1"):
        request(client, "POST", inventory, 201, json={"product_id": product_id, "quantity": quantity})
    item = request(client, "GET", f"{inventory}/{product_id}", 200)
    expect(Decimal(str(item["quantity"])) == 3, "Stock after top-ups must be 3")
    item = request(client, "POST", f"{inventory}/{product_id}/adjust", 200, json={"delta": "-1"})
    expect(Decimal(str(item["quantity"])) == 2, "Stock after deduction must be 2")

    tracked = f"{base}/tracked-products"
    request(client, "POST", tracked, 201, json={"product_id": product_id, "minimum_quantity": "2.500"})
    shortage = request(client, "GET", f"{tracked}/low-stock", 200)
    item = next((row for row in shortage if row["product_id"] == product_id), None)
    expect(item is not None, "Tracked product missing from shopping list")
    missing = Decimal(str(item["minimum_quantity"])) - Decimal(str(item["current_quantity"]))
    expect(missing == Decimal("0.500"), "Shortage must be 0.500")

    request(client, "POST", f"{base}/leave", 204)
    request(client, "GET", base, 404)
    request(client, "GET", f"/products/{product_id}", 200)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Smart Pantry's common HTTP scenario.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url, timeout=15) as client:
        run(client)
    print("Common HTTP scenario passed")


if __name__ == "__main__":
    main()
