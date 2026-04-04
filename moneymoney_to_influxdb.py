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
    raw = run_applescript(
        'tell application "MoneyMoney"\n'
        '    export accounts\n'
        "end tell"
    )
    return plistlib.loads(raw)


def fetch_portfolio():
    raw = run_applescript(
        'tell application "MoneyMoney"\n'
        '    export portfolio as "plist"\n'
        "end tell"
    )
    return plistlib.loads(raw)


def bank_code(account: dict) -> str:
    code = account.get("bankCode") or account.get("attributes", {}).get("bankIdentifier")
    return str(code)[:4] if code else "other"


def first_present(data: dict, keys: tuple[str, ...], default=None):
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return value
    return default


def as_float(value):
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return float(str(value).replace(",", "."))


def build_records(accounts: list[dict]) -> list[dict]:
    records = []
    timestamp = datetime.now(timezone.utc)
    for acc in accounts:
        if acc.get("group"):
            continue

        # MoneyMoney returns one balance tuple per currency.
        for balance_entry in acc.get("balance", []):
            amount, currency = balance_entry[0], balance_entry[1]
            records.append(
                {
                    "account": acc.get("name", "unknown"),
                    "bank_code": bank_code(acc),
                    "currency": currency,
                    "balance": float(amount),
                    "timestamp": timestamp,
                }
            )

    return records


def build_account_lookup(accounts: list[dict]) -> dict[str, dict]:
    return {
        account["uuid"]: account
        for account in accounts
        if not account.get("group") and account.get("uuid")
    }


def extract_position_records(portfolio_data, account_lookup: dict[str, dict]) -> list[dict]:
    records = []
    if not isinstance(portfolio_data, dict):
        return records

    # Portfolio export is a flat list; each position references its depot via accountUuid.
    for position in portfolio_data.get("portfolio", []):
        if not isinstance(position, dict):
            continue

        market_value = as_float(first_present(position, ("amount", "marketValue", "value")))
        security_name = first_present(position, ("name", "securityName", "title"))
        account = account_lookup.get(position.get("accountUuid", ""))

        if market_value is None or security_name is None or account is None:
            continue

        record = {
            "account": account.get("name", "unknown"),
            "bank_code": bank_code(account),
            "security_name": security_name,
            "symbol": first_present(position, ("symbol", "ticker", "market")),
            "isin": first_present(position, ("isin",)),
            "wkn": first_present(position, ("wkn", "securityNumber")),
            "currency": first_present(position, ("currencyOfAmount", "currency", "currencyOfPrice"), "unknown"),
            "market_value": market_value,
            "quantity": as_float(first_present(position, ("quantity", "pieces", "shares", "count"))),
            "price": as_float(first_present(position, ("price", "currentPrice", "marketPrice", "unitPrice"))),
            "profit_absolute": as_float(first_present(position, ("absoluteProfit",))),
            "profit_relative": as_float(first_present(position, ("relativeProfit",))),
            "timestamp": datetime.now(timezone.utc),
        }
        records.append(record)

    return records


def build_account_points(records: list[dict], measurement: str) -> list[Point]:
    points = []
    for record in records:
        p = (
            Point(measurement)
            .tag("account", record["account"])
            .tag("bank_code", record["bank_code"])
            .tag("currency", record["currency"])
            .field("balance", record["balance"])
            .time(record["timestamp"])
        )
        points.append(p)

    return points


def build_portfolio_points(records: list[dict], measurement: str) -> list[Point]:
    points = []
    for record in records:
        p = (
            Point(measurement)
            .tag("account", record["account"])
            .tag("bank_code", record["bank_code"])
            .tag("security_name", record["security_name"])
            .tag("currency", record["currency"])
            .field("market_value", record["market_value"])
            .time(record["timestamp"])
        )
        # Optional identifiers and performance fields depend on the connected broker.
        if record.get("symbol"):
            p.tag("symbol", record["symbol"])
        if record.get("isin"):
            p.tag("isin", record["isin"])
        if record.get("wkn"):
            p.tag("wkn", record["wkn"])
        if record.get("quantity") is not None:
            p.field("quantity", record["quantity"])
        if record.get("price") is not None:
            p.field("price", record["price"])
        if record.get("profit_absolute") is not None:
            p.field("profit_absolute", record["profit_absolute"])
        if record.get("profit_relative") is not None:
            p.field("profit_relative", record["profit_relative"])
        points.append(p)

    return points


def print_table(title: str, headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> None:
    if not rows:
        return

    widths = [
        max(len(header), *(len(str(row[idx])) for row in rows))
        for idx, header in enumerate(headers)
    ]

    def format_row(row: tuple[str, ...]) -> str:
        return " | ".join(str(value).ljust(widths[idx]) for idx, value in enumerate(row))

    separator = "-+-".join("-" * width for width in widths)
    print(title)
    print(format_row(headers))
    print(separator)
    for row in rows:
        print(format_row(row))
    print()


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
    portfolio_measurement = icfg.get("portfolio_measurement", "portfolio_position")
    dry_run = icfg.getboolean("dry_run", fallback=False)

    accounts = fetch_accounts()
    portfolio = fetch_portfolio()
    records = build_records(accounts)
    # Portfolio entries need the account export to resolve depot names and bank codes.
    account_lookup = build_account_lookup(accounts)
    portfolio_records = extract_position_records(portfolio, account_lookup)

    if not records and not portfolio_records:
        log.info("Keine Konten oder Depotpositionen gefunden")
        return

    if dry_run:
        account_rows = [
            (
                record["account"],
                record["bank_code"],
                record["currency"],
                f'{record["balance"]:.2f}',
                record["timestamp"].isoformat(),
            )
            for record in records
        ]
        portfolio_rows = [
            (
                record["account"],
                record["security_name"],
                record["currency"],
                f'{record["market_value"]:.2f}',
                f'{record["quantity"]:.6f}' if record["quantity"] is not None else "",
                f'{record["price"]:.6f}' if record["price"] is not None else "",
                f'{record["profit_absolute"]:.2f}' if record["profit_absolute"] is not None else "",
                f'{record["profit_relative"]:.2f}' if record["profit_relative"] is not None else "",
                record["timestamp"].isoformat(),
            )
            for record in portfolio_records
        ]
        print_table(
            "Kontostände",
            ("account", "bank_code", "currency", "balance", "timestamp"),
            account_rows,
        )
        print_table(
            "Depotpositionen",
            (
                "account",
                "security_name",
                "currency",
                "market_value",
                "quantity",
                "price",
                "profit_eur",
                "profit_pct",
                "timestamp",
            ),
            portfolio_rows,
        )
        log.info(
            "Dry-run aktiv: %d Kontostände und %d Depotpositionen wurden nicht an InfluxDB gesendet",
            len(records),
            len(portfolio_records),
        )
        return

    account_points = build_account_points(records, measurement)
    portfolio_points = build_portfolio_points(portfolio_records, portfolio_measurement)

    with InfluxDBClient(url=url, token=token, org=org) as client:
        write_api = client.write_api(write_options=SYNCHRONOUS)
        if account_points:
            write_api.write(bucket=bucket, org=org, record=account_points)
        if portfolio_points:
            write_api.write(bucket=bucket, org=org, record=portfolio_points)

    log.info(
        "Geschrieben: %d Kontostände, %d Depotpositionen",
        len(account_points),
        len(portfolio_points),
    )


if __name__ == "__main__":
    main()
