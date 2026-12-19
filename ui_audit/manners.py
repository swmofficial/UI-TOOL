"""Crawl manners: ``--respect-robots`` and ``--pause``. Both are off by default.

    The styling of one card is UI; 300 cards with no pagination is UX.

The rules half is plain Python and testable with no browser. :class:`Manners` holds a live
crawl to them: every page request, and every redirect hop of one, waits its turn and is
checked against robots.txt before it leaves the browser. What a page loads for itself (its
CSS, images, scripts, frames) is the browser's own traffic and is not paced.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

#: The name robots.txt can address this tool by. Otherwise the ``*`` group applies.
AGENT = "ui_audit"

#: (is it an Allow, path pattern)
Rule = Tuple[bool, str]


def parse_robots(text: str) -> List[Rule]:
    """The rules that apply to us: the group naming :data:`AGENT`, else the ``*`` group."""
    groups: List[Tuple[List[str], List[Rule]]] = []
    in_agents = False
    for raw in (text or "").splitlines():
        match = re.match(r"\s*([A-Za-z-]+)\s*:\s*(.*?)\s*$", raw.split("#", 1)[0])
        if not match:
            continue
        field, value = match.group(1).lower(), match.group(2)
        if field == "user-agent":
            if not in_agents:
                groups.append(([], []))
            groups[-1][0].append(value.lower())
            in_agents = True
        elif field in ("allow", "disallow"):
            in_agents = False
            if groups and value:  # an empty Disallow allows everything: no rule at all
                groups[-1][1].append((field == "allow", value))
    ours = [g for g in groups if AGENT in g[0]] or [g for g in groups if "*" in g[0]]
    return [rule for _, rules in ours for rule in rules]


def allows(rules: List[Rule], url: str) -> bool:
    """Longest matching rule wins, Allow wins a tie. ``*`` matches anything, ``$`` the end."""
    parsed = urlparse(url)
    target = (parsed.path or "/") + ("?" + parsed.query if parsed.query else "")
    best: Optional[Rule] = None
    for allow, path in rules:
        anchored = path.endswith("$")
        body = path[:-1] if anchored else path
        pattern = ".*".join(re.escape(part) for part in body.split("*")) + ("$" if anchored else "")
        if not re.match(pattern, target):
            continue
        if best is None or len(path) > len(best[1]) or (len(path) == len(best[1]) and allow):
            best = (allow, path)
    return best is None or best[0]


class Manners:
    """Holds one Playwright page to robots.txt and to a pause between page requests."""

    def __init__(self, context: Any, page: Any, respect_robots: bool, pause_ms: int) -> None:
        self.request = context.request
        self.respect_robots = respect_robots
        self.pause = pause_ms / 1000.0
        self.refused: List[str] = []  # pages robots.txt kept us from
        self._last: Optional[float] = None
        self._rules: Dict[str, List[Rule]] = {}
        # Chrome's own hook, not page.route(): routing would switch the HTTP cache off and
        # make every page re-download the site's assets. It fires once per redirect hop.
        self._cdp = context.new_cdp_session(page)
        self._main_frame = self._cdp.send("Page.getFrameTree")["frameTree"]["frame"]["id"]
        self._cdp.on("Fetch.requestPaused", self._on_request)
        self._cdp.send("Fetch.enable", {"patterns": [{"urlPattern": "*", "resourceType": "Document"}]})

    def _on_request(self, event: Dict[str, Any]) -> None:
        url = event["request"]["url"]
        if event["frameId"] == self._main_frame and url.startswith(("http://", "https://")):
            if event.get("redirectedRequestId"):
                self.touch()  # the previous hop was answered just now
            if not self.allowed(url):
                self.refused.append(url)
                # "Aborted": any other reason loads Chrome's error page, which interrupts the next visit
                self._cdp.send("Fetch.failRequest",
                               {"requestId": event["requestId"], "errorReason": "Aborted"})
                return
            self._wait()
        self._cdp.send("Fetch.continueRequest", {"requestId": event["requestId"]})

    def _wait(self) -> None:
        """Until ``pause`` after the last answer or the end of the last page visit."""
        while self._last is not None and time.monotonic() < self._last + self.pause:
            time.sleep(max(0.0, self._last + self.pause - time.monotonic()))

    def touch(self) -> None:
        """The site was busy with us until now: the next pause starts here."""
        self._last = time.monotonic()

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        origin = "{}://{}".format(parsed.scheme, parsed.netloc)
        if origin not in self._rules:
            self._rules[origin] = self._load(origin + "/robots.txt")
        return allows(self._rules[origin], url)

    def _load(self, url: str) -> List[Rule]:
        try:
            for _ in range(6):
                self._wait()
                response = self.request.get(url, max_redirects=0, timeout=10000)
                self.touch()
                location = response.headers.get("location")
                if 300 <= response.status < 400 and location:
                    url = urljoin(url, location)
                    continue
                if response.status >= 500:
                    return [(False, "/")]  # unavailable: assume nothing is allowed (RFC 9309)
                return parse_robots(response.text()) if response.status < 300 else []
        except Exception:  # noqa: BLE001 -- no answer: the page request fails the same way and is reported
            pass
        return []
