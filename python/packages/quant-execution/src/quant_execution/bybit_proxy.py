"""An operator-selected local HTTP CONNECT route for pinned Bybit TLS connections."""

import re
from http.client import HTTPResponse
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, Request

_LOCAL_PROXY = re.compile(r"http://(?:127[.]0[.]0[.]1|localhost|\[::1\]):([1-9][0-9]{0,4})/?")


def mainnet_proxy_url(value: str) -> str:
    """Accept an explicit port on a loopback authority without credentials."""
    match = _LOCAL_PROXY.fullmatch(value)
    if match is None or int(match[1]) > 65535:
        raise ValueError("Mainnet proxy requires a loopback HTTP URL with an explicit port")
    return value.removesuffix("/")


class MainnetProxyHttpsHandler(HTTPSHandler):
    """Tunnel HTTPS through the selected proxy without consulting ambient bypass lists."""

    def __init__(self, proxy_url: str) -> None:
        super().__init__()
        self._authority = urlsplit(mainnet_proxy_url(proxy_url)).netloc

    def https_open(self, req: Request) -> HTTPResponse:
        req.set_proxy(self._authority, "http")
        return super().https_open(req)
