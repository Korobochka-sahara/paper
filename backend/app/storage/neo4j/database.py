import os

from dotenv import load_dotenv
from neo4j import GraphDatabase


def database_name():
    return os.getenv('NEO4J_DATABASE', 'neo4j')


def create_driver():
    load_dotenv()
    password = os.getenv('NEO4J_PASSWORD')
    if not password:
        raise RuntimeError('Set NEO4J_PASSWORD in backend/.env')
    return GraphDatabase.driver(
        os.getenv('NEO4J_URI', 'bolt://127.0.0.1:7687'),
        auth=(os.getenv('NEO4J_USERNAME', 'neo4j'), password),
    )
