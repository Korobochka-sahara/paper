"""1 HTTP сценарий для каждого СУБД"""
import argparse
from subprocess import CalledProcessError
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import httpx

from experiments.sandbox import PORTS, api

DATABASES = ("sqlite", *PORTS)


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def request(client, method, path, status, **kwargs):
    response = client.request(method, path, **kwargs)
    detail = ''
    if response.status_code >= 400:
        try:
            detail = str(response.json().get('detail', ''))
        except ValueError:
            detail = 'Non-JSON error response'
    expect(
        response.status_code == status,
        f'{method} {path}: expected {status}, got {response.status_code}. {detail}',
    )
    return response.json() if response.content else None


def auth(tokens):
    return {'Authorization': f"Bearer {tokens['access_token']}"}


def decimal(value):
    return Decimal(str(value))


def run(client: httpx.Client) -> None:
    suffix = uuid4().hex[:12]
    password = uuid4().hex

    def register(label):
        credentials = {'email': f'{label}-{suffix}@example.com', 'password': password}
        user = request(client, 'POST', '/auth/register', 201, json={**credentials, 'username': label})
        tokens = request(client, 'POST', '/auth/login', 200, json=credentials)
        return user, credentials, tokens

    owner, credentials, tokens = register('Owner')
    member, _, member_tokens = register('Member')
    admin, _, admin_tokens = register('Admin')
    outsider, _, outsider_tokens = register('Outsider')
    owner_headers = auth(tokens)
    member_headers = auth(member_tokens)
    admin_headers = auth(admin_tokens)
    outsider_headers = auth(outsider_tokens)

    request(client, 'POST', '/auth/register', 409, json={**credentials, 'username': 'Duplicate'})
    request(client, 'POST', '/auth/login', 401, json={**credentials, 'password': 'wrong'})
    request(client, 'GET', '/auth/me', 401)
    request(client, 'GET', '/auth/me', 401, headers={'Authorization': 'Bearer invalid'})
    me = request(client, 'GET', '/auth/me', 200, headers=owner_headers)
    expect(me['id'] == owner['id'], 'Wrong current user')

    product_data = {
        'name': f'Молоко {suffix}', 'brand': f'Brand{suffix}',
        'barcode': f'study-{suffix}', 'category': 'dairy', 'unit': 'pcs',
        'package_quantity': '0.750', 'package_unit': 'l',
    }
    request(client, 'POST', '/products', 401, json=product_data)
    product = request(client, 'POST', '/products', 201, headers=owner_headers, json=product_data)
    product_id = product['id']
    loaded = request(client, 'GET', f'/products/{product_id}', 200)
    expect(loaded == product, 'Product changed after reading')
    expect(decimal(loaded['package_quantity']) == Decimal('.750'), 'Package precision lost')
    request(client, 'POST', '/products', 409, headers=owner_headers, json=product_data)
    request(client, 'POST', '/products', 422, headers=owner_headers, json={**product_data, 'category': 'unknown'})
    request(client, 'POST', '/products', 422, headers=owner_headers, json={**product_data, 'package_quantity': '0'})
    request(client, 'GET', '/products/0', 422)
    missing_id = 2147483647
    request(client, 'GET', f'/products/{missing_id}', 404)
    for query in (product_data['name'], product_data['brand'], f'малако {suffix}'):
        matches = request(client, 'GET', '/products/search', 200, params={'q': query, 'limit': 100})
        expect(any(row['id'] == product_id for row in matches), f'Product missing from search: {query}')
    page = request(client, 'GET', '/products/search', 200, params={'q': product_data['name'], 'limit': 2})
    next_page = request(client, 'GET', '/products/search', 200, params={'q': product_data['name'], 'limit': 1, 'offset': 1})
    expect(next_page == page[1:2], 'Search pagination is inconsistent')
    expect(request(client, 'GET', '/products/search', 200, params={'q': '   '}) == [], 'Blank search should be empty')
    request(client, 'GET', '/products/search', 422, params={'q': 'milk', 'limit': 0})
    for _ in range(2):
        request(client, 'POST', '/products', 201, headers=owner_headers, json={**product_data, 'barcode': None})

    concurrent_barcode = f'race-{suffix}'

    def create_same_barcode(_):
        return client.post('/products', headers=owner_headers, json={**product_data, 'barcode': concurrent_barcode})

    with ThreadPoolExecutor(max_workers=2) as pool:
        created = list(pool.map(create_same_barcode, range(2)))
    expect(sorted(row.status_code for row in created) == [201, 409], 'Concurrent barcode creation must produce one product')

    household = request(client, 'POST', '/households', 201, headers=owner_headers, json={'name': f'Study {suffix}'})
    base = f"/households/{household['id']}"
    inventory = f'{base}/inventory'
    tracked = f'{base}/tracked-products'
    members = f'{base}/members'
    stock_path = f'{inventory}/{product_id}'
    tracked_path = f'{tracked}/{product_id}'
    expect(any(row['id'] == household['id'] for row in request(client, 'GET', '/households', 200, headers=owner_headers)), 'Household missing from list')
    request(client, 'GET', base, 404, headers=outsider_headers)
    for path in (inventory, tracked, f'{tracked}/low-stock'):
        request(client, 'GET', path, 403, headers=outsider_headers)
    request(client, 'GET', members, 404, headers=outsider_headers)
    request(client, 'POST', inventory, 403, headers=outsider_headers, json={'product_id': product_id, 'quantity': '1'})
    request(client, 'POST', tracked, 403, headers=outsider_headers, json={'product_id': product_id})

    for target in (member, admin):
        added = request(client, 'POST', members, 201, headers=owner_headers, json={'user_id': target['id']})
        expect(added['joined_at'] is not None and added['role'] == 'MEMBER', 'Incorrect new member')
    request(client, 'POST', members, 409, headers=owner_headers, json={'user_id': member['id']})
    request(client, 'POST', members, 403, headers=member_headers, json={'user_id': outsider['id']})
    request(client, 'POST', members, 404, headers=owner_headers, json={'user_id': missing_id})
    request(client, 'PATCH', f"{members}/{admin['id']}/role", 200, headers=owner_headers, json={'role': 'ADMIN'})
    request(client, 'PATCH', f"{members}/{owner['id']}/role", 403, headers=admin_headers, json={'role': 'MEMBER'})
    request(client, 'PATCH', f"{members}/{member['id']}/role", 409, headers=owner_headers, json={'role': 'OWNER'})
    request(client, 'DELETE', f"{members}/{owner['id']}", 409, headers=owner_headers)
    listed = request(client, 'GET', members, 200, headers=owner_headers)
    expect([row['user_id'] for row in listed] == [owner['id'], member['id'], admin['id']], 'Members must follow join order')

    request(client, 'GET', stock_path, 404, headers=owner_headers)
    request(client, 'POST', inventory, 404, headers=owner_headers, json={'product_id': missing_id, 'quantity': '1'})
    request(client, 'POST', inventory, 422, headers=owner_headers, json={'product_id': product_id, 'quantity': '-1'})
    request(client, 'POST', inventory, 422, headers=owner_headers, json={'product_id': product_id, 'quantity': '0.0001'})
    for amount in ('0.125', '0.875'):
        request(client, 'POST', inventory, 201, headers=member_headers, json={'product_id': product_id, 'quantity': amount})
    expect(decimal(request(client, 'GET', stock_path, 200, headers=owner_headers)['quantity']) == 1, 'Top-up lost precision')

    def top_up(_):
        request(client, 'POST', inventory, 201, headers=member_headers, json={'product_id': product_id, 'quantity': '0.001'})

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(top_up, range(8)))
    expect(decimal(request(client, 'GET', stock_path, 200, headers=owner_headers)['quantity']) == Decimal('1.008'), 'Concurrent top-ups lost updates')
    request(client, 'PATCH', stock_path, 409, headers=owner_headers, json={'quantity': '3', 'expected_quantity': '1'})
    request(client, 'PATCH', stock_path, 200, headers=owner_headers, json={'quantity': '3', 'expected_quantity': '1.008'})
    item = request(client, 'POST', f'{stock_path}/adjust', 200, headers=owner_headers, json={'delta': '-5'})
    expect(decimal(item['quantity']) == 0, 'Deduction should stop at zero')
    request(client, 'POST', f'{stock_path}/adjust', 422, headers=owner_headers, json={'delta': '0'})
    request(client, 'PATCH', stock_path, 200, headers=owner_headers, json={'quantity': '9999999.999'})
    request(client, 'POST', inventory, 409, headers=owner_headers, json={'product_id': product_id, 'quantity': '.001'})
    request(client, 'POST', f'{stock_path}/adjust', 409, headers=owner_headers, json={'delta': '.001'})
    expect(decimal(request(client, 'GET', stock_path, 200, headers=owner_headers)['quantity']) == Decimal('9999999.999'), 'Failed overflow changed stock')
    request(client, 'DELETE', stock_path, 204, headers=owner_headers)
    request(client, 'DELETE', stock_path, 404, headers=owner_headers)
    request(client, 'PATCH', stock_path, 404, headers=owner_headers, json={'quantity': '1'})

    request(client, 'POST', tracked, 404, headers=owner_headers, json={'product_id': missing_id})
    request(client, 'POST', tracked, 422, headers=owner_headers, json={'product_id': product_id, 'minimum_quantity': '0'})
    request(client, 'POST', tracked, 201, headers=owner_headers, json={'product_id': product_id, 'minimum_quantity': '2.500'})
    request(client, 'POST', tracked, 409, headers=owner_headers, json={'product_id': product_id})
    low = request(client, 'GET', f'{tracked}/low-stock', 200, headers=owner_headers)
    expect(len(low) == 1 and decimal(low[0]['current_quantity']) == 0, 'Missing stock must count as zero')
    request(client, 'POST', inventory, 201, headers=owner_headers, json={'product_id': product_id, 'quantity': '2.500'})
    expect(request(client, 'GET', f'{tracked}/low-stock', 200, headers=owner_headers) == [], 'Equal stock must not be low')
    request(client, 'PATCH', tracked_path, 200, headers=member_headers, json={'minimum_quantity': '3.000'})
    low = request(client, 'GET', f'{tracked}/low-stock', 200, headers=owner_headers)
    expect(decimal(low[0]['minimum_quantity']) - decimal(low[0]['current_quantity']) == Decimal('.500'), 'Wrong shortage')
    expect(len(request(client, 'GET', tracked, 200, headers=owner_headers)) == 1, 'Wrong tracked list')
    expect(len(request(client, 'GET', inventory, 200, headers=owner_headers)) == 1, 'Wrong inventory list')
    request(client, 'DELETE', tracked_path, 204, headers=owner_headers)
    request(client, 'DELETE', tracked_path, 404, headers=owner_headers)
    request(client, 'PATCH', tracked_path, 404, headers=owner_headers, json={'minimum_quantity': '1'})

    request(client, 'POST', members, 201, headers=admin_headers, json={'user_id': outsider['id']})
    request(client, 'DELETE', f"{members}/{outsider['id']}", 204, headers=admin_headers)
    request(client, 'POST', f'{base}/leave', 204, headers=owner_headers)
    listed = request(client, 'GET', members, 200, headers=admin_headers)
    expect(next(row for row in listed if row['user_id'] == admin['id'])['role'] == 'OWNER', 'Owner must transfer to admin')
    request(client, 'POST', f'{base}/leave', 204, headers=admin_headers)
    expect(request(client, 'GET', members, 200, headers=member_headers)[0]['role'] == 'OWNER', 'Owner must transfer to remaining member')
    request(client, 'POST', f'{base}/leave', 204, headers=member_headers)
    request(client, 'GET', base, 404, headers=member_headers)
    request(client, 'GET', f'/products/{product_id}', 200)

    limited = [request(client, 'POST', '/households', 201, headers=owner_headers, json={'name': f'Limit {index}'}) for index in range(5)]
    request(client, 'POST', '/households', 409, headers=owner_headers, json={'name': 'Sixth'})
    for row in limited:
        request(client, 'POST', f"/households/{row['id']}/leave", 204, headers=owner_headers)

    def refresh(_):
        return client.post('/auth/refresh', json={'refresh_token': tokens['refresh_token']})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(refresh, range(2)))
    expect(sorted(row.status_code for row in results) == [200, 401], 'Only one concurrent refresh may succeed')
    renewed = next(row.json() for row in results if row.status_code == 200)
    request(client, 'POST', '/auth/refresh', 401, json={'refresh_token': tokens['refresh_token']})
    request(client, 'GET', '/auth/me', 200, headers=auth(renewed))
    request(client, 'POST', '/auth/logout', 204, json={'refresh_token': renewed['refresh_token']})
    request(client, 'POST', '/auth/refresh', 401, json={'refresh_token': renewed['refresh_token']})
    request(client, 'POST', '/auth/refresh', 401, json={'refresh_token': 'invalid'})
    request(client, 'POST', '/auth/refresh', 401, json={'refresh_token': renewed['access_token']})


def detect_storage(url):
    response = httpx.get(url.rstrip('/') + '/', timeout=10, trust_env=False)
    response.raise_for_status()
    db = response.headers.get('X-Pantry-Storage')
    if db not in DATABASES:
        raise RuntimeError('Cannot detect storage. Restart the API or specify --db instead of --base-url.')
    return db


def main() -> None:
    parser = argparse.ArgumentParser(description='Run the common storage HTTP contract test.')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--base-url', help='Detect storage via GET / only. Tests run on a temporary API.')
    source.add_argument('--db', choices=DATABASES, default='sqlite')
    args = parser.parse_args()
    try:
        db = detect_storage(args.base_url) if args.base_url else args.db
        print(f'Running isolated HTTP scenario: {db}', flush=True)
        with api(db, isolated=True) as url, httpx.Client(base_url=url, timeout=30, trust_env=False) as client:
            run(client)
    except (httpx.HTTPError, RuntimeError, OSError, CalledProcessError) as error:
        parser.exit(1, f'Common HTTP scenario failed: {error}\n')
    print('Temporary database removed')
    print('Common HTTP scenario passed')


if __name__ == '__main__':
    main()
