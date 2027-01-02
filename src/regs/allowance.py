"""Keeps the page free: pauses it before the month's free hours on Azure run out.

Azure's own budget only sends a warning, hours late. This runs every six hours beside the app.
Once a day it also asks the page one question, so that a fault is noticed on a quiet day. Asking
wakes the page for several minutes, so asking every time would use about a third of the hours.

Run with: python -m regs.allowance
"""

import datetime as dt
import json
import os
import time

import httpx

AZURE = "https://management.azure.com"
QUESTION = "What fall should a drain have?"


def main() -> None:
    now = dt.datetime.now(dt.UTC)
    with httpx.Client(timeout=60) as web:
        app = App(web, os.environ["REGS_APP_ID"], _token(web))
        did = keep_free(app, now, float(os.environ["REGS_FREE_HOURS"]))
        print(did)
        if due(now, did):
            print(f"answered in {ask(web, os.environ['REGS_APP_URL']):.1f} s")


class App:
    def __init__(self, web: httpx.Client, app: str, token: str):
        self.web, self.address = web, f"{AZURE}{app}"
        self.headers = {"Authorization": f"Bearer {token}"}

    def hours_awake(self, now: dt.datetime) -> float:
        """Every minute since the month began in which a copy was running, for each release."""
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        reply = self.web.get(
            f"{self.address}/providers/Microsoft.Insights/metrics",
            headers=self.headers,
            params={
                "api-version": "2023-10-01",
                "metricnames": "Replicas",
                "aggregation": "Maximum",
                "interval": "PT1M",
                "timespan": f"{start:%Y-%m-%dT%H:%M:%SZ}/{now:%Y-%m-%dT%H:%M:%SZ}",
                "$filter": "revisionName eq '*'",
            },
        )
        return minutes(reply.raise_for_status().json()) / 60

    def paused(self) -> bool:
        reply = self.web.get(self.address, headers=self.headers, params=VERSION)
        return reply.raise_for_status().json()["properties"].get("runningStatus") == "Stopped"

    def pause(self) -> None:
        self._post("stop")

    def wake(self) -> None:
        self._post("start")

    def _post(self, action: str) -> None:
        reply = self.web.post(f"{self.address}/{action}", headers=self.headers, params=VERSION)
        reply.raise_for_status()


VERSION = {"api-version": "2025-01-01"}


def keep_free(app: App, now: dt.datetime, limit: float) -> str:
    hours, paused = app.hours_awake(now), app.paused()
    print(f"awake for {hours:.1f} hours this month; the limit is {limit:.0f}")
    if hours >= limit:
        if not paused:
            app.pause()
        return "paused"
    if paused:  # a new month has begun
        app.wake()
        return "woken"
    return "running"


def due(now: dt.datetime, did: str) -> bool:
    """Ask in the morning, and whenever the page has just been woken."""
    return did == "woken" or (did == "running" and 6 <= now.hour < 12)


def minutes(metrics: dict) -> float:
    return sum(
        point.get("maximum") or 0
        for metric in metrics["value"]
        for series in metric["timeseries"]
        for point in series["data"]
    )


def ask(web: httpx.Client, page: str) -> float:
    """Seconds taken to answer. Fails unless the page finds something, so that Azure records it."""
    start = time.perf_counter()
    reply = web.post(f"{page}/ask", json={"question": QUESTION}, timeout=120).raise_for_status()
    last = json.loads(reply.text.splitlines()[-1])
    if last["step"] != "found" or not last["pages"]:
        raise SystemExit(f"the page didn't answer: {last}")
    return time.perf_counter() - start


def _token(web: httpx.Client) -> str:
    """Azure gives the job a short-lived pass for its own identity, so it has no password."""
    reply = web.get(
        os.environ["IDENTITY_ENDPOINT"],
        headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]},
        params={
            "api-version": "2019-08-01",
            "resource": AZURE,
            "client_id": os.environ["AZURE_CLIENT_ID"],
        },
    )
    return reply.raise_for_status().json()["access_token"]


if __name__ == "__main__":
    main()
