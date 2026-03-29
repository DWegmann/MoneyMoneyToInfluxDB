# MoneyMoneyToInfluxDB
A Python script to export the current account balances from
[MoneyMoney](https://moneymoney-app.com/) and send them to
[InfluxDB v2](https://www.influxdata.com/products/influxdb/).

> **Based on** [ma4nn/moneymoney-sum-by-bank](https://github.com/ma4nn/moneymoney-sum-by-bank)
> — this project adapts the MoneyMoney AppleScript API approach
> and extends it with InfluxDB v2 support.

> **This app was completely coded by Claude Sonnet 4.6**

I wanted to create this app to have my account balances in influxdb so I can see them on my Grafana Dashboard where I have other metrcis visualised from my smart home.

---

## Features

- Reads all account balances from MoneyMoney via AppleScript
- Writes them to InfluxDB v2 using the official Python client
- Supports multiple currencies per account
- Groups accounts by bank code as InfluxDB tags
- Can be run manually or scheduled via `cron` / `launchd`
- Dry-run mode: prints InfluxDB Line Protocol to the console
  without writing anything

---

## Requirements

- macOS (AppleScript is required)
- [MoneyMoney](https://moneymoney-app.com/) must be **unlocked**
  when the script runs
- Python 3.10+
- InfluxDB v2 instance (local or remote)

---

## Installation

```bash
# 1. Clone the repository
git clone https://github.com/YOUR_USERNAME/moneymoney-to-influxdb.git
cd moneymoney-to-influxdb

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create the config file
cp config.ini.example config.ini
```

Then edit `config.ini` with your InfluxDB credentials (see below).

---

## Configuration

```ini
[influx2]
url         = http://localhost:8086
org         = my-org
token       = my-token
bucket      = moneymoney
measurement = account_balance
```

| Key           | Description                                    |
|---------------|------------------------------------------------|
| `url`         | URL of your InfluxDB v2 instance               |
| `org`         | InfluxDB organisation name                     |
| `token`       | InfluxDB API token with write access           |
| `bucket`      | Target bucket (will be created if missing)     |
| `measurement` | InfluxDB measurement name                      |

---

## Usage

### Write balances to InfluxDB

```bash
python3 moneymoney_to_influxdb.py
```
