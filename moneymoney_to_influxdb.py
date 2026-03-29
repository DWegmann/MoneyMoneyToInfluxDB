#!/usr/bin/env python3
import configparser
import logging
import plistlib
import subprocess
from datetime import datetime, timezone

from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def run_applescript(script: str) -> bytes:
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode().strip() or "AppleScript error")
    return proc.stdout


def fetch_accounts() -> list[dict]:
    raw = run_applescript('tell application "MoneyMoney" to export accounts')
    return plistlib.loads(raw)


def bank_code(account: dict) -> str:
    code = account.get("bankCode") or account.get("attributes", {}).get("bankIdentifier")
    return str(code)[:4] if code else "other"


def build_points(accounts: list[dict], measurement: str) -> list[Point]:
    points = []
    for acc in accounts:
        if acc.get("portfolio") or acc.get("group"):
            continue

        for balance_entry in acc.get("balance", []):
            amount, currency = balance_entry[0], balance_entry[1]
            p = (
                Point(measurement)
                .tag("account", acc.get("name", "unknown"))
                .tag("bank_code", bank_code(acc))
                .tag("currency", currency)
                .field("balance", float(amount))
                .time(datetime.now(timezone.utc))
            )
            points.append(p)

    return points


def main():
    import os
    cfg = configparser.ConfigParser()
    script_dir = os.path.dirname(os.path.abspath(__file__))
    cfg.read(os.path.join(script_dir, "config.ini"))

    icfg = cfg["influx2"]
    url = icfg.get("url", "http://localhost:8086")
    org = icfg.get("org", "")
    token = icfg.get("token", "")
    bucket = icfg.get("bucket", "moneymoney")
    measurement = icfg.get("measurement", "account_balance")

    accounts = fetch_accounts()
    points = build_points(accounts, measurement)

    if not points:
        log.info("Keine Konten gefunden")
        return

    with InfluxDBClient(url=url, token=token, org=org) as client:
        write_api = client.write_api(write_options=SYNCHRONOUS)
        write_api.write(bucket=bucket, org=org, record=points)

    log.info("Geschrieben: %d Punkte", len(points))


if __name__ == "__main__":
    main()