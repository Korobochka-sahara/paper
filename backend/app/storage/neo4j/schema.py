from app.storage.neo4j.database import database_name


def prepare_schema(driver):
    unique_properties = (
        ('Product', 'id'), ('Product', 'barcode'),
        ('User', 'id'), ('User', 'email'),
        ('Household', 'id'), ('RefreshToken', 'id'),
        ('RefreshToken', 'token_hash'), ('Counter', 'name'),
    )
    with driver.session(database=database_name()) as session:
        for label, property_name in unique_properties:
            name = f'{label.lower()}_{property_name}_unique'
            session.run(
                f'CREATE CONSTRAINT {name} IF NOT EXISTS '
                f'FOR (n:{label}) REQUIRE n.{property_name} IS UNIQUE'
            ).consume()
        for label, counter in (('Product', 'product'), ('User', 'user'), ('Household', 'household'), ('RefreshToken', 'refresh_token')):
            session.run(
                f'MATCH (n:{label}) WITH coalesce(max(n.id),0) AS maximum '
                'MERGE (c:Counter {name:$name}) ON CREATE SET c.value=maximum '
                'SET c.value=CASE WHEN c.value < maximum THEN maximum ELSE c.value END',
                name=counter,
            ).consume()
