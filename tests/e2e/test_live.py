import os
import urllib.error
import urllib.request

import pytest

BASE = os.environ.get("MTGATHER_URL", "http://127.0.0.1:8010")

pytestmark = pytest.mark.e2e


def fetch(path, cookie=None):
    request = urllib.request.Request(BASE + path, headers={"User-Agent": "mtgather-tests"})
    if cookie:
        request.add_header("Cookie", cookie)
    return urllib.request.urlopen(request, timeout=10)


@pytest.fixture(scope="module", autouse=True)
def reachable():
    try:
        fetch("/")
    except (urllib.error.URLError, OSError) as exc:
        pytest.skip("app not reachable at %s (%s)" % (BASE, exc))


@pytest.mark.parametrize("path", ["/", "/parties/", "/deck/"])
def test_pages_answer(path):
    with fetch(path) as response:
        assert response.status == 200
        assert b"<html" in response.read()


def test_language_cookie_renders_french():
    with fetch("/", cookie="django_language=fr") as response:
        assert 'lang="fr"' in response.read().decode()


@pytest.mark.parametrize("path", ["/", "/deck/"])
def test_spanish_leaves_no_english_labels(path):
    with fetch(path, cookie="django_language=es") as response:
        body = response.read().decode()
    for english in ("card lines", "matches recorded", "uncommon", "Wildcards needed"):
        assert english not in body, "%s still shows %r" % (path, english)


def test_pages_survive_the_healthcheck_url():
    with fetch("/") as response:
        assert response.status == 200
        assert b"MT Gather" in response.read()
