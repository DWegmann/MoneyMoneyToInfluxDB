# MoneyMoney → InfluxDB

Python script for exporting balances and depot positions from
[MoneyMoney](https://moneymoney-app.com/) into
[InfluxDB v2](https://www.influxdata.com/products/influxdb/).

The script uses MoneyMoney's AppleScript interface and writes the
resulting data with the official InfluxDB Python client.

> **Based on** [ma4nn/moneymoney-sum-by-bank](https://github.com/ma4nn/moneymoney-sum-by-bank)
> and extended for InfluxDB v2 plus portfolio export.

> **This app was completely coded by Claude Sonnet 4.6 and ChatGPT Codex**

I wanted to create this app to have my account balances in influxdb so I can see them on my Grafana Dashboard where I have other metrics visualized from my smart home.

## Features

- Exports all account balances from MoneyMoney
- Exports all securities from depot accounts
- Writes balances and depot positions to separate InfluxDB measurements
- Stores optional portfolio performance data such as profit in EUR and percent
- Supports multiple currencies per account
- Adds account and bank code as tags
- Includes a `dry_run` mode that prints tables to the console instead of writing
- Can be run manually or via `cron` / `launchd`

## Requirements

- macOS
- [MoneyMoney](https://moneymoney-app.com/) with AppleScript support
- MoneyMoney must be unlocked while the script runs
- Python 3.10+
- InfluxDB v2 instance

## Installation

```bash
git clone https://github.com/YOUR_USERNAME/moneymoney-to-influxdb.git
cd moneymoney-to-influxdb
pip3 install -r requirements.txt
cp config.ini.example config.ini
```

After that, edit `config.ini`.

## Configuration

Example:

```ini
[influx2]
url = http://localhost:8086
org = my-org
token = my-token
bucket = moneymoney
measurement = account_balance
portfolio_measurement = portfolio_position
dry_run = false
```

Options:

| Key | Description |
|---|---|
| `url` | URL of the InfluxDB v2 instance |
| `org` | InfluxDB organization |
| `token` | InfluxDB API token with write permission |
| `bucket` | Target bucket |
| `measurement` | Measurement name for account balances |
| `portfolio_measurement` | Measurement name for securities in depot accounts |
| `dry_run` | If `true`, no data is written to InfluxDB |

## Written Data

The script writes two different measurement types.

### Account balances

Configured via `measurement`, default `account_balance`.

Tags:

- `account`
- `bank_code`
- `currency`

Fields:

- `balance`

### Portfolio positions

Configured via `portfolio_measurement`, default `portfolio_position`.

Tags:

- `account`
- `bank_code`
- `security_name`
- `currency`
- optional: `symbol`
- optional: `isin`
- optional: `wkn`

Fields:

- `market_value`
- optional: `quantity`
- optional: `price`
- optional: `profit_absolute`
- optional: `profit_relative`

Notes:

- Portfolio positions are mapped back to the corresponding depot using `accountUuid`
  from the MoneyMoney portfolio export.
- Some brokers or depot providers do not deliver all optional fields.
- Similar security names are not necessarily duplicates. Use `isin` or `wkn`
  to distinguish positions reliably.

## Usage

Regular run:

```bash
python3 moneymoney_to_influxdb.py
```

Dry-run:

```ini
[influx2]
dry_run = true
```

In `dry_run` mode the script prints two console tables:

- account balances
- portfolio positions including value, quantity, price, profit in EUR and profit in percent

Nothing is written to InfluxDB in this mode.

## Example Use Cases

- Track account balances over time in Grafana
- Track individual securities in depot accounts
- Monitor unrealized profit and relative performance per position
- Validate MoneyMoney export data before writing to InfluxDB via `dry_run`
