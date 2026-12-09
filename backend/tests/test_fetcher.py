import pytest

from app.services.fetcher import FetchError, validate_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/sub",
        "http://localhost/sub",
        "http://10.0.0.1/sub",
        "http://169.254.169.254/latest/meta-data",
        "file:///etc/passwd",
        "ftp://example.com/sub",
    ],
)
def test_ssrf_blocks_dangerous_targets(url):
    with pytest.raises(FetchError):
        validate_url(url)


def test_public_url_allowed():
    validate_url("https://example.com/sub", allow_private=False)
