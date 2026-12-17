import os

from fastapi.testclient import TestClient

from app.data_source import get_source
from app.main import app

# Tests never start the automatic grouping loop, whatever .env says (load_dotenv keeps this value)
os.environ["AUTO_GROUP"] = "off"

TEST_USER, TEST_PASSWORD = "SIM-T01", "clave-de-prueba"


def logged_in_client(source) -> TestClient:
    """Client on the given source, with a fictitious user already logged in."""
    source.add_user(TEST_USER, TEST_PASSWORD)
    app.dependency_overrides[get_source] = lambda: source
    client = TestClient(app)
    assert client.post("/api/auth/login", json={"username": TEST_USER, "password": TEST_PASSWORD}).status_code == 200
    return client
