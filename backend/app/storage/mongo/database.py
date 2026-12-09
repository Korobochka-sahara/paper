import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient


ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


def create_client() -> MongoClient:
    load_dotenv(ENV_FILE)

    uri = os.getenv("MONGO_URI")
    if not uri:
        raise RuntimeError("Set MONGO_URI in backend/.env")

    return MongoClient(
        uri,
        tz_aware=True,
        serverSelectionTimeoutMS=5000,
    )


def database_name() -> str:
    return os.getenv("MONGO_DATABASE", "smart_pantry_mongo")