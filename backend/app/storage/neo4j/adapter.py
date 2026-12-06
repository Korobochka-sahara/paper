from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib

from neo4j.exceptions import ConstraintError
from pwdlib import PasswordHash

from app.schemas.auth import UserResponse
from app.schemas.household import HouseholdResponse, HouseholdMemberResponse
from app.schemas.inventory_item import InventoryItemResponse
from app.schemas.product import ProductResponse
from app.schemas.tracked_product import TrackedProductResponse
from app.storage.contracts import RefreshTokenState
from app.storage.errors import (
    ProductConflictError, HouseholdNotFoundError, HouseholdMemberNotFoundError,
    HouseholdPermissionError, HouseholdConflictError, ProductNotFoundError,
    InventoryNotFoundError, InventoryConflictError, TrackedProductNotFoundError,
    TrackedProductConflictError,
)
from app.storage import product_matching
from app.security import REFRESH_TOKEN_EXPIRE_DAYS

PASSWORD_HASH = PasswordHash.recommended()
SCALE = Decimal('1000')
MAX_QUANTITY = 9999999999


def milli(value):
    return int(value * SCALE)

def quantity(value):
    return Decimal(value) / SCALE

def product_response(node):
    data = dict(node)
    for field in ('barcode', 'brand', 'package_unit'):
        data.setdefault(field, None)
    stored = data.pop('package_quantity_milli', None)
    if type(stored) is not int or stored <= 0:
        raise ValueError('Invalid stored product package quantity')
    data['package_quantity'] = quantity(stored)
    return ProductResponse.model_validate(data)


class Neo4jStorage:
    def __init__(self, session):
        self.session = session
        self.transaction = None

    def _run(self, query, **parameters):
        runner = self.transaction if self.transaction is not None else self.session
        return runner.run(query, **parameters)

    @contextmanager
    def _write(self):
        if self.transaction is not None:
            yield self.transaction
            return
        with self.session.begin_transaction() as tx:
            yield tx
            tx.commit()

    def close(self):
        if self.transaction is not None:
            self.transaction.rollback()
            self.transaction.close()
            self.transaction = None

    def commit(self):
        if self.transaction is not None:
            self.transaction.commit()
            self.transaction.close()
            self.transaction = None

    @staticmethod
    def _next_id(tx, name):
        return tx.run('MATCH (c:Counter {name:$name}) SET c.value=c.value+1 RETURN c.value AS id', name=name).single()['id']

    @staticmethod
    def _lock_household(tx, household_id):
        tx.run('MATCH (h:Household {id:$id}) SET h._lock=true REMOVE h._lock', id=household_id).consume()

    @staticmethod
    def _member(tx, household_id, user_id):
        row = tx.run('MATCH (:User {id:$u})-[m:MEMBER_OF]->(:Household {id:$h}) RETURN m', u=user_id, h=household_id).single()
        return dict(row['m']) if row else None

    @classmethod
    def _access(cls, tx, household_id, user_id):
        member = cls._member(tx, household_id, user_id)
        if member is None:
            raise HouseholdPermissionError('User is not a member of this household')
        return member

    @staticmethod
    def _manage(member):
        if member is None or member['role'] not in ('OWNER', 'ADMIN'):
            raise HouseholdPermissionError('You do not have permission to perform this action')

    def get_product(self, product_id):
        row = self._run('MATCH (p:Product {id:$id}) RETURN p', id=product_id).single()
        return product_response(row['p']) if row else None

    def create_product(self, product_data):
        properties = product_data.model_dump(mode='json', exclude={'package_quantity'})
        properties['package_quantity_milli'] = milli(product_data.package_quantity)
        try:
            with self._write() as tx:
                product_id = self._next_id(tx, 'product')
                row = tx.run('CREATE (p:Product) SET p=$props, p.id=$id RETURN p', props=properties, id=product_id).single()
                response = product_response(row['p'])
            return response
        except ConstraintError as error:
            if product_data.barcode is not None and self._run('MATCH (p:Product {barcode:$barcode}) RETURN p.id', barcode=product_data.barcode).single():
                raise ProductConflictError('Product with this barcode already exists') from error
            raise

    def get_user(self, user_id):
        row = self._run('MATCH (u:User {id:$id}) RETURN u', id=user_id).single()
        return UserResponse.model_validate(dict(row['u'])) if row else None

    def register_user(self, user_data):
        hashed = PASSWORD_HASH.hash(user_data.password)
        try:
            with self._write() as tx:
                if tx.run('MATCH (u:User {email:$email}) RETURN u.id', email=user_data.email).single():
                    raise ValueError('Email already registered')
                user_id = self._next_id(tx, 'user')
                row = tx.run('CREATE (u:User {id:$id, email:$email, username:$username, password_hash:$hashed}) RETURN u', id=user_id, email=user_data.email, username=user_data.username, hashed=hashed).single()
                response = UserResponse.model_validate(dict(row['u']))
            return response
        except ConstraintError as error:
            if self._run('MATCH (u:User {email:$email}) RETURN u.id', email=user_data.email).single():
                raise ValueError('Email already registered') from error
            raise

    def authenticate_user(self, email, password):
        row = self._run('MATCH (u:User {email:$email}) RETURN u', email=email).single()
        if row is None or not PASSWORD_HASH.verify(password, row['u']['password_hash']):
            return None
        return UserResponse.model_validate(dict(row['u']))

    def _token_transaction(self):
        if self.transaction is None:
            self.transaction = self.session.begin_transaction()
        return self.transaction

    def get_refresh_token(self, token_hash):
        tx = self._token_transaction()
        row = tx.run('MATCH (t:RefreshToken {token_hash:$hash}) SET t._lock=true REMOVE t._lock RETURN t', hash=token_hash).single()
        if row is None:
            return None
        token = row['t']
        return RefreshTokenState(expires_at=token['expires_at'].to_native(), revoked_at=token['revoked_at'].to_native() if token.get('revoked_at') else None)

    def save_refresh_token(self, user_id, refresh_token):
        tx = self._token_transaction()
        now = datetime.now(timezone.utc)
        token_id = self._next_id(tx, 'refresh_token')
        tx.run('MATCH (u:User {id:$user}) CREATE (u)-[:HAS_REFRESH_TOKEN]->(:RefreshToken {id:$id, token_hash:$hash, created_at:$now, expires_at:$expires})', user=user_id, id=token_id, hash=hashlib.sha256(refresh_token.encode()).hexdigest(), now=now, expires=now+timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)).consume()

    def revoke_refresh_token(self, refresh_token):
        tx = self._token_transaction()
        tx.run('MATCH (t:RefreshToken {token_hash:$hash}) SET t._lock=true REMOVE t._lock WITH t WHERE t.revoked_at IS NULL SET t.revoked_at=$now', hash=hashlib.sha256(refresh_token.encode()).hexdigest(), now=datetime.now(timezone.utc)).consume()

    def cleanup_refresh_tokens(self):
        now = datetime.now(timezone.utc)
        with self._write() as tx:
            row = tx.run('MATCH (t:RefreshToken) WHERE t.expires_at < $now OR t.revoked_at < $cutoff WITH collect(t) AS tokens FOREACH (t IN tokens | DETACH DELETE t) RETURN size(tokens) AS total', now=now, cutoff=now-timedelta(days=7)).single()
            return row['total']

    def require_household_access(self, household_id, user_id):
        self._access(self.transaction or self.session, household_id, user_id)

    def create_household(self, household_data, user_id):
        with self._write() as tx:
            tx.run('MATCH (u:User {id:$id}) SET u._lock=true REMOVE u._lock', id=user_id).consume()
            count = tx.run("MATCH (:User {id:$id})-[:MEMBER_OF {role:'OWNER'}]->(h:Household) RETURN count(h) AS total", id=user_id).single()['total']
            if count >= 5:
                raise HouseholdConflictError('You can create a maximum of 5 households')
            household_id = self._next_id(tx, 'household')
            tx.run("MATCH (u:User {id:$user}) CREATE (h:Household {id:$id, name:$name}) CREATE (u)-[:MEMBER_OF {role:'OWNER', joined_at:$now}]->(h)", user=user_id, id=household_id, name=household_data.name, now=datetime.now(timezone.utc)).consume()
            return HouseholdResponse(id=household_id, name=household_data.name)

    def get_user_households(self, user_id):
        return [HouseholdResponse.model_validate(dict(row['h'])) for row in self._run('MATCH (:User {id:$id})-[:MEMBER_OF]->(h:Household) RETURN h ORDER BY h.id', id=user_id)]

    def get_household_for_user(self, household_id, user_id):
        row = self._run('MATCH (:User {id:$u})-[:MEMBER_OF]->(h:Household {id:$h}) RETURN h', u=user_id, h=household_id).single()
        return HouseholdResponse.model_validate(dict(row['h'])) if row else None

    @staticmethod
    def _member_response(row):
        return HouseholdMemberResponse.model_validate({'user_id': row['u']['id'], 'user': dict(row['u']), 'role': row['m']['role'], 'joined_at': row['m']['joined_at'].to_native()})

    def get_household_members(self, household_id, user_id):
        runner = self.transaction or self.session
        if self._member(runner, household_id, user_id) is None:
            raise HouseholdNotFoundError('Household not found')
        return [self._member_response(row) for row in self._run('MATCH (u:User)-[m:MEMBER_OF]->(:Household {id:$h}) RETURN u,m ORDER BY m.joined_at,u.id', h=household_id)]

    def add_household_member(self, household_id, current_user_id, member_data):
        with self._write() as tx:
            self._lock_household(tx, household_id)
            member = self._member(tx, household_id, current_user_id)
            if member is None:
                raise HouseholdNotFoundError('Household not found')
            self._manage(member)
            count = tx.run('MATCH (:User)-[m:MEMBER_OF]->(:Household {id:$h}) RETURN count(m) AS total', h=household_id).single()['total']
            if count >= 20:
                raise HouseholdConflictError('Household can have a maximum of 20 members')
            if tx.run('MATCH (u:User {id:$id}) RETURN u.id', id=member_data.user_id).single() is None:
                raise HouseholdNotFoundError('User not found')
            if self._member(tx, household_id, member_data.user_id):
                raise HouseholdConflictError('User is already a member of this household')
            row = tx.run("MATCH (u:User {id:$u}),(h:Household {id:$h}) CREATE (u)-[m:MEMBER_OF {role:'MEMBER', joined_at:$now}]->(h) RETURN u,m", u=member_data.user_id, h=household_id, now=datetime.now(timezone.utc)).single()
            return self._member_response(row)

    def _managed_target(self, tx, household_id, current_user_id, target_user_id):
        self._lock_household(tx, household_id)
        current = self._member(tx, household_id, current_user_id)
        self._manage(current)
        target = self._member(tx, household_id, target_user_id)
        if target is None:
            raise HouseholdMemberNotFoundError('Member not found')
        return current, target

    def update_household_member_role(self, household_id, current_user_id, target_user_id, new_role):
        with self._write() as tx:
            current, target = self._managed_target(tx, household_id, current_user_id, target_user_id)
            if new_role.value == 'OWNER':
                raise HouseholdConflictError('Owner role cannot be assigned this way')
            if target['role'] == 'OWNER':
                raise HouseholdPermissionError('Owner role cannot be changed this way')
            if current['role'] == 'ADMIN' and target['role'] != 'MEMBER':
                raise HouseholdPermissionError('Admin can only change roles of members')
            row = tx.run('MATCH (u:User {id:$u})-[m:MEMBER_OF]->(:Household {id:$h}) SET m.role=$role RETURN u,m', u=target_user_id, h=household_id, role=new_role.value).single()
            return self._member_response(row)

    def remove_household_member(self, household_id, current_user_id, target_user_id):
        with self._write() as tx:
            current, target = self._managed_target(tx, household_id, current_user_id, target_user_id)
            if current_user_id == target_user_id:
                raise HouseholdConflictError('You cannot remove yourself from the household')
            if target['role'] == 'OWNER':
                raise HouseholdPermissionError('Owner cannot be removed')
            if current['role'] == 'ADMIN' and target['role'] == 'ADMIN':
                raise HouseholdPermissionError('Admin cannot remove another admin')
            tx.run('MATCH (:User {id:$u})-[m:MEMBER_OF]->(:Household {id:$h}) DELETE m', u=target_user_id, h=household_id).consume()

    def leave_household(self, household_id, user_id):
        with self._write() as tx:
            self._lock_household(tx, household_id)
            member = self._member(tx, household_id, user_id)
            if member is None:
                raise HouseholdNotFoundError('Household not found')
            if member['role'] == 'OWNER':
                others = list(tx.run('MATCH (u:User)-[m:MEMBER_OF]->(:Household {id:$h}) WHERE u.id <> $u RETURN u.id AS id,m.role AS role ORDER BY u.username,u.id', h=household_id, u=user_id))
                if not others:
                    tx.run('MATCH (h:Household {id:$h}) DETACH DELETE h', h=household_id).consume()
                    return
                admins = [row for row in others if row['role'] == 'ADMIN']
                successor = (admins or others)[0]['id']
                tx.run("MATCH (:User {id:$u})-[m:MEMBER_OF]->(:Household {id:$h}) SET m.role='OWNER'", u=successor, h=household_id).consume()
            tx.run('MATCH (:User {id:$u})-[m:MEMBER_OF]->(:Household {id:$h}) DELETE m', u=user_id, h=household_id).consume()

    @staticmethod
    def _inventory(tx, household_id, product_id):
        row = tx.run('MATCH (:Household {id:$h})-[s:HAS_STOCK]->(:Product {id:$p}) RETURN s.quantity_milli AS quantity', h=household_id, p=product_id).single()
        return InventoryItemResponse(household_id=household_id, product_id=product_id, quantity=quantity(row['quantity'])) if row else None

    def get_inventory_item(self, household_id, product_id):
        return self._inventory(self.transaction or self.session, household_id, product_id)

    def get_household_inventory(self, household_id):
        return [InventoryItemResponse(household_id=household_id, product_id=row['id'], quantity=quantity(row['quantity'])) for row in self._run('MATCH (:Household {id:$h})-[s:HAS_STOCK]->(p:Product) RETURN p.id AS id,s.quantity_milli AS quantity ORDER BY p.id', h=household_id)]

    def _stock_write(self, tx, household_id, user_id):
        self._lock_household(tx, household_id)
        self._access(tx, household_id, user_id)

    def create_inventory_item(self, household_id, user_id, item_data):
        with self._write() as tx:
            self._stock_write(tx, household_id, user_id)
            if tx.run('MATCH (p:Product {id:$p}) RETURN p.id', p=item_data.product_id).single() is None:
                raise ProductNotFoundError('Product not found')
            existing = self._inventory(tx, household_id, item_data.product_id)
            new_quantity = milli(existing.quantity) + milli(item_data.quantity) if existing else milli(item_data.quantity)
            if new_quantity > MAX_QUANTITY:
                raise InventoryConflictError('Quantity exceeds maximum 9999999.999')
            tx.run('MATCH (h:Household {id:$h}),(p:Product {id:$p}) MERGE (h)-[s:HAS_STOCK]->(p) SET s.quantity_milli=$quantity', h=household_id, p=item_data.product_id, quantity=new_quantity).consume()
            return self._inventory(tx, household_id, item_data.product_id)

    def update_inventory_item(self, household_id, user_id, product_id, item_data):
        with self._write() as tx:
            self._stock_write(tx, household_id, user_id)
            item = self._inventory(tx, household_id, product_id)
            if item is None:
                raise InventoryNotFoundError('Inventory item not found')
            if item_data.quantity is not None:
                if item_data.expected_quantity is not None and item.quantity != item_data.expected_quantity:
                    raise InventoryConflictError('Stock changed; reload before setting quantity')
                tx.run('MATCH (:Household {id:$h})-[s:HAS_STOCK]->(:Product {id:$p}) SET s.quantity_milli=$quantity', h=household_id, p=product_id, quantity=milli(item_data.quantity)).consume()
                item.quantity = item_data.quantity
            return item

    def change_inventory_quantity(self, household_id, user_id, product_id, delta):
        with self._write() as tx:
            self._stock_write(tx, household_id, user_id)
            item = self._inventory(tx, household_id, product_id)
            if item is None:
                raise InventoryNotFoundError('Inventory item not found')
            value = max(0, milli(item.quantity) + milli(delta))
            if value > MAX_QUANTITY:
                raise InventoryConflictError('Quantity exceeds maximum 9999999.999')
            tx.run('MATCH (:Household {id:$h})-[s:HAS_STOCK]->(:Product {id:$p}) SET s.quantity_milli=$quantity', h=household_id, p=product_id, quantity=value).consume()
            item.quantity = quantity(value)
            return item

    def delete_inventory_item(self, household_id, user_id, product_id):
        with self._write() as tx:
            self._stock_write(tx, household_id, user_id)
            if self._inventory(tx, household_id, product_id) is None:
                raise InventoryNotFoundError('Inventory item not found')
            tx.run('MATCH (:Household {id:$h})-[s:HAS_STOCK]->(:Product {id:$p}) DELETE s', h=household_id, p=product_id).consume()

    @staticmethod
    def _tracked(tx, household_id, product_id):
        row = tx.run('MATCH (:Household {id:$h})-[t:TRACKS]->(:Product {id:$p}) RETURN t.minimum_quantity_milli AS minimum', h=household_id, p=product_id).single()
        return TrackedProductResponse(household_id=household_id, product_id=product_id, minimum_quantity=quantity(row['minimum'])) if row else None

    def get_household_tracked_products(self, household_id):
        return [TrackedProductResponse(household_id=household_id, product_id=row['id'], minimum_quantity=quantity(row['minimum'])) for row in self._run('MATCH (:Household {id:$h})-[t:TRACKS]->(p:Product) RETURN p.id AS id,t.minimum_quantity_milli AS minimum ORDER BY p.id', h=household_id)]

    def create_tracked_product(self, household_id, user_id, data):
        with self._write() as tx:
            self._stock_write(tx, household_id, user_id)
            if tx.run('MATCH (p:Product {id:$p}) RETURN p.id', p=data.product_id).single() is None:
                raise ProductNotFoundError('Product not found')
            if self._tracked(tx, household_id, data.product_id):
                raise TrackedProductConflictError('Product is already being tracked')
            tx.run('MATCH (h:Household {id:$h}),(p:Product {id:$p}) CREATE (h)-[:TRACKS {minimum_quantity_milli:$minimum}]->(p)', h=household_id, p=data.product_id, minimum=milli(data.minimum_quantity)).consume()
            return self._tracked(tx, household_id, data.product_id)

    def update_tracked_product(self, household_id, user_id, product_id, data):
        with self._write() as tx:
            self._stock_write(tx, household_id, user_id)
            if self._tracked(tx, household_id, product_id) is None:
                raise TrackedProductNotFoundError('Tracked product not found')
            tx.run('MATCH (:Household {id:$h})-[t:TRACKS]->(:Product {id:$p}) SET t.minimum_quantity_milli=$minimum', h=household_id, p=product_id, minimum=milli(data.minimum_quantity)).consume()
            return self._tracked(tx, household_id, product_id)

    def delete_tracked_product(self, household_id, user_id, product_id):
        with self._write() as tx:
            self._stock_write(tx, household_id, user_id)
            if self._tracked(tx, household_id, product_id) is None:
                raise TrackedProductNotFoundError('Tracked product not found')
            tx.run('MATCH (:Household {id:$h})-[t:TRACKS]->(:Product {id:$p}) DELETE t', h=household_id, p=product_id).consume()

    def get_low_stock_products(self, household_id):
        rows = self._run('MATCH (h:Household {id:$h})-[t:TRACKS]->(p:Product) OPTIONAL MATCH (h)-[s:HAS_STOCK]->(p) WITH p,t,coalesce(s.quantity_milli,0) AS current WHERE current < t.minimum_quantity_milli RETURN p.id AS id,t.minimum_quantity_milli AS minimum,current ORDER BY p.id', h=household_id)
        return [(TrackedProductResponse(household_id=household_id, product_id=row['id'], minimum_quantity=quantity(row['minimum'])), quantity(row['current'])) for row in rows]

    def _catalog(self):
        return [product_response(row['p']) for row in self._run('MATCH (p:Product) RETURN p ORDER BY p.id')]

    def search_catalog_products(self, query, limit=20, offset=0):
        if not product_matching.normalize_name(query):
            return []
        return product_matching.search_catalog_products(
            self._catalog(), query, limit, offset,
        )

    def find_product_candidates(self, receipt_item, limit=3, min_score=45.0):
        return product_matching.find_product_candidates(
            self._catalog(), receipt_item, limit, min_score,
        )
