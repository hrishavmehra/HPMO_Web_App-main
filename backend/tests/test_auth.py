"""Unit and API integration tests for HPMO user sign-up, login, and sessions."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.services.auth_store import AuthStore, get_auth_store


def _build_auth_client(test_settings, tmp_path):
    app = create_app()
    auth_store = AuthStore(db_path=tmp_path / "auth_test.sqlite3")
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_auth_store] = lambda: auth_store
    return TestClient(app), auth_store


def test_signup_login_me_and_logout_flow(test_settings, tmp_path):
    client, _store = _build_auth_client(test_settings, tmp_path)

    # 1. Sign up
    signup_res = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Ada Lovelace",
            "email": "Ada@Example.edu",
            "password": "secure-password-123",
            "organization": "HPC Lab",
        },
    )
    assert signup_res.status_code == 201
    signup_data = signup_res.json()
    assert signup_data["token_type"] == "bearer"
    assert signup_data["access_token"]
    assert signup_data["user"]["full_name"] == "Ada Lovelace"
    assert signup_data["user"]["email"] == "ada@example.edu"
    assert signup_data["user"]["organization"] == "HPC Lab"

    token = signup_data["access_token"]

    # 2. Fetch current user with bearer token
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "ada@example.edu"

    # 3. Duplicate email rejected with 409
    dup_res = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Another User",
            "email": "ada@example.edu",
            "password": "another-password-123",
        },
    )
    assert dup_res.status_code == 409

    # 4. Login with valid credentials
    login_res = client.post(
        "/api/auth/login",
        json={"email": "ada@example.edu", "password": "secure-password-123"},
    )
    assert login_res.status_code == 200
    login_token = login_res.json()["access_token"]
    assert login_token

    # 5. Login with wrong password fails with 401
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "ada@example.edu", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # 6. Logout invalidates the token
    logout_res = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {login_token}"},
    )
    assert logout_res.status_code == 200
    assert logout_res.json()["status"] == "signed_out"

    me_after_logout = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {login_token}"},
    )
    assert me_after_logout.status_code == 401


def test_signup_validation_rejects_bad_email_or_short_password(test_settings, tmp_path):
    client, _store = _build_auth_client(test_settings, tmp_path)

    bad_email = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Test User",
            "email": "not-an-email",
            "password": "valid-password-123",
        },
    )
    assert bad_email.status_code == 422

    short_pw = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Test User",
            "email": "user@example.com",
            "password": "short",
        },
    )
    assert short_pw.status_code == 422
