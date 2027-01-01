import datetime
from urllib.parse import urljoin

import pytest
import responses
from freezegun import freeze_time

from tgtg import (
    AUTH_BY_EMAIL_ENDPOINT,
    BASE_URL,
    DEFAULT_ACCESS_TOKEN_LIFETIME,
    REFRESH_ENDPOINT,
    TgtgClient,
)
from tgtg.exceptions import TgtgAPIError, TgtgLoginError, TgtgPollingError

from .constants import tgtg_client_fake_tokens


def test_login_with_tokens():
    responses.add(
        responses.POST,
        urljoin(BASE_URL, REFRESH_ENDPOINT),
        json={
            "access_token": "test",
            "refresh_token": "test_",
        },
        status=200,
        adding_headers={"set-cookie": "sweet sweet cookie"},
    )
    client = TgtgClient(**tgtg_client_fake_tokens)
    client.login()
    assert client.access_token == "test"
    assert client.refresh_token == "test_"
    assert client.cookie == "sweet sweet cookie"


def test_refresh_token_after_some_time(client):
    # login the client for the first time
    client.login()
    new_access_token = "new_access_token"
    new_refresh_token = "new_refresh_token"

    responses.replace(
        responses.POST,
        urljoin(BASE_URL, REFRESH_ENDPOINT),
        json={"access_token": new_access_token, "refresh_token": new_refresh_token},
        status=200,
        headers={"set-cookie": "sweet sweet cookie"},
    )

    # token lifetime is ok, no need to refresh
    with freeze_time(datetime.datetime.now() + datetime.timedelta(seconds=DEFAULT_ACCESS_TOKEN_LIFETIME)):
        client.login()
        assert client.access_token != new_access_token
        assert client.refresh_token != new_refresh_token

    # token lifetime expired, refresh needed
    with freeze_time(datetime.datetime.now() + datetime.timedelta(seconds=DEFAULT_ACCESS_TOKEN_LIFETIME + 1)):
        client.login()
        assert client.access_token == new_access_token
        assert client.refresh_token == new_refresh_token


def test_refresh_token_after_a_day(client):
    client.login()
    responses.replace(
        responses.POST,
        urljoin(BASE_URL, REFRESH_ENDPOINT),
        json={"access_token": "new_access_token", "refresh_token": "new_refresh_token"},
        status=200,
        headers={"set-cookie": "sweet sweet cookie"},
    )

    with freeze_time(datetime.datetime.now() + datetime.timedelta(days=1, hours=1)):
        client.login()
    assert client.access_token == "new_access_token"
    assert client.refresh_token == "new_refresh_token"


def test_refresh_token_when_clock_moved_back(client):
    client.login()
    responses.replace(
        responses.POST,
        urljoin(BASE_URL, REFRESH_ENDPOINT),
        json={"access_token": "new_access_token", "refresh_token": "new_refresh_token"},
        status=200,
        headers={"set-cookie": "sweet sweet cookie"},
    )

    with freeze_time(datetime.datetime.now() - datetime.timedelta(hours=1)):
        client.login()
    assert client.access_token == "new_access_token"
    assert client.refresh_token == "new_refresh_token"


def test_refresh_token_fail(client):
    client.login()
    old_access_token = client.access_token
    old_refresh_token = client.refresh_token

    responses.replace(
        responses.POST,
        urljoin(BASE_URL, REFRESH_ENDPOINT),
        json={},
        status=400,
    )
    with freeze_time(datetime.datetime.now() + datetime.timedelta(seconds=DEFAULT_ACCESS_TOKEN_LIFETIME + 1)):
        with pytest.raises(TgtgAPIError):
            client.login()
        assert old_access_token == client.access_token
        assert old_refresh_token == client.refresh_token


def test_login_empty_fail():
    with pytest.raises(TypeError):
        TgtgClient().login()


def test_get_credentials(client):

    assert client.get_credentials() == {
        "access_token": "an_access_token",
        "cookie": "sweet sweet cookie",
        "refresh_token": "a_refresh_token",
    }


def test_login_with_terms_state():
    """Test login fails for new users who haven't accepted terms."""
    responses.add(
        responses.POST,
        urljoin(BASE_URL, AUTH_BY_EMAIL_ENDPOINT),
        json={"state": "TERMS"},
        status=200,
    )
    client = TgtgClient(email="newuser@test.com")
    with pytest.raises(TgtgPollingError) as exc_info:
        client.login()
    assert "not linked to a tgtg account" in str(exc_info.value)


def test_login_with_unknown_state():
    """Test login fails with unknown state."""
    responses.add(
        responses.POST,
        urljoin(BASE_URL, AUTH_BY_EMAIL_ENDPOINT),
        json={"state": "UNKNOWN_STATE"},
        status=200,
    )
    client = TgtgClient(email="test@test.com")
    with pytest.raises(TgtgLoginError) as exc_info:
        client.login()
    assert exc_info.value.args[0] == 200


def test_login_with_too_many_requests():
    """Test login fails with too many requests error."""
    responses.add(
        responses.POST,
        urljoin(BASE_URL, AUTH_BY_EMAIL_ENDPOINT),
        json={},
        status=429,  # TOO_MANY_REQUESTS
    )
    client = TgtgClient(email="test@test.com")
    with pytest.raises(TgtgAPIError) as exc_info:
        client.login()
    assert "Too many requests" in exc_info.value.args[1]
