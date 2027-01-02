"""The check that pauses the page before the free hours run out."""

import datetime as dt

import httpx
import pytest

from regs import allowance

NOW = dt.datetime(2027, 1, 20, 6, tzinfo=dt.UTC)
APP = "/subscriptions/s/resourceGroups/g/providers/Microsoft.App/containerApps/regs"


class Azure:
    """Answers like Azure's own service, and remembers what it was told to do."""

    def __init__(self, awake: int, status: str = "Running"):
        self.awake, self.status, self.told = awake, status, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            self.told.append(request.url.path.rsplit("/")[-1])
            return httpx.Response(202)
        if request.url.path.endswith("/metrics"):
            assert request.url.params["timespan"].startswith("2027-01-01T00:00:00Z/")
            old = [{"maximum": 1}] * (self.awake - 1) + [{}, {"maximum": 0}]
            new = [{"maximum": 1}]
            series = [{"data": old}, {"data": new}]
            return httpx.Response(200, json={"value": [{"timeseries": series}]})
        return httpx.Response(200, json={"properties": {"runningStatus": self.status}})


@pytest.mark.parametrize(
    ("hours", "status", "said", "told"),
    [
        (35, "Running", "running", []),
        (36, "Running", "paused", ["stop"]),
        (40, "Stopped", "paused", []),
        (1, "Stopped", "woken", ["start"]),
    ],
)
def test_the_page_is_paused_at_the_limit_and_woken_next_month(hours, status, said, told):
    azure = Azure(hours * 60, status)
    app = allowance.App(httpx.Client(transport=httpx.MockTransport(azure)), APP, "pass")
    assert allowance.keep_free(app, NOW, 36) == said
    assert azure.told == told


def test_it_asks_once_a_day_and_after_waking_the_page():
    runs = [NOW.replace(hour=hour) for hour in (0, 6, 12, 18)]
    assert [allowance.due(run, "running") for run in runs] == [False, True, False, False]
    assert allowance.due(runs[0], "woken")
    assert not allowance.due(runs[1], "paused")


def test_hours_that_cannot_be_read_are_an_error_and_not_nought():
    broken = httpx.MockTransport(lambda _: httpx.Response(403))
    app = allowance.App(httpx.Client(transport=broken), APP, "pass")
    with pytest.raises(httpx.HTTPStatusError):
        allowance.keep_free(app, NOW, 36)


@pytest.mark.parametrize(
    ("line", "fine"),
    [
        ('{"step": "found", "pages": [{"page": "1"}]}', True),
        ('{"step": "found", "pages": []}', False),
        ('{"step": "error", "why": "broken"}', False),
    ],
)
def test_the_question_fails_unless_pages_are_found(line, fine):
    web = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, text=line)))
    if fine:
        assert allowance.ask(web, "https://example.com") >= 0
    else:
        with pytest.raises(SystemExit):
            allowance.ask(web, "https://example.com")
