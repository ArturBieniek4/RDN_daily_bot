from datetime import date, datetime, timedelta

import requests
import holidays
import time
from bs4 import BeautifulSoup

import dotenv
from telegram_notifier import Notifier

dotenv.load_dotenv()
notifier = Notifier()

TARGET_URL_TEMPLATE = "https://tge.pl/energia-elektryczna-rdn-tge-base?date_start={date}&iframe=1"
FETCH_TIME = {"hour": 10, "minute": 30}  # Fetch every day at 10:30
fetched_today = False
last_delivery_date_sent = None


def calcprice(row, dt):
    G13_LOW = 0.0349
    G13_MED = 0.1883
    G13_HIGH = 0.3332
    winter = dt.month>=10 or dt.month <=3
    hour, price = row
    price=price/1000+0.0892
    if dt.weekday()>4 or dt in holidays.PL(): price+=G13_LOW
    else:
        if hour>=7 and hour<13: price+=G13_MED
        else:
            if winter:
                if hour>=16 and hour<21: price+=G13_HIGH
                else: price+=G13_LOW
            else:
                if hour>=19 and hour<22: price+=G13_HIGH
                else: price+=G13_LOW
    price += 0.03210 # stawka jakościowa
    price += 0.00350 # opłata OZE
    price += 0.00300 # opłata kogeneracyjna
    price *= 1.23
    return [hour, price]

def _download_hourly_page(trading_date: date) -> str:
    url = TARGET_URL_TEMPLATE.format(date=trading_date.isoformat())
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    return response.text


def _parse_hourly_prices(content: str, trading_date: date):
    soup = BeautifulSoup(content, "html.parser")
    hourly_table = None
    for table in soup.find_all("table"):
        headers = [th.get_text(strip=True) for th in table.find_all("th")]
        if "Czas" in headers and "Kurs (PLN/MWh)" in headers:
            hourly_table = table
            break

    if hourly_table is None:
        raise ValueError("Could not locate hourly price table")

    hourly_data = []
    for row in hourly_table.find_all("tr"):
        cells = [td.get_text(strip=True) for td in row.find_all("td")]
        if len(cells) < 2 or "-" not in cells[0]:
            continue
        try:
            hour = int(cells[0].split("-")[0])
            price = float(cells[1].replace(" ", "").replace(",", "."))
        except ValueError:
            continue
        hourly_data.append((hour, price))

    if not hourly_data:
        raise ValueError("Could not parse hourly data from page")

    hourly_data.sort(key=lambda item: item[0])
    delivery_date = trading_date + timedelta(days=1)
    return delivery_date, hourly_data


def fetch_site():
    global fetched_today, last_delivery_date_sent
    try:
        trading_date = date.today()
        report_content = _download_hourly_page(trading_date)
        delivery_date, hourly_prices = _parse_hourly_prices(
            report_content, trading_date
        )
        if last_delivery_date_sent == delivery_date:
            print(
                f"Report for {delivery_date.strftime('%d-%m-%Y')} already sent. "
                "Waiting for the next report."
            )
            fetched_today = False
            time.sleep(300)
            return
        data = [calcprice((hour, price), delivery_date) for hour, price in hourly_prices]
        msg = f"Dla dostawy w dniu {delivery_date.strftime('%d-%m-%Y')}\n"
        for hour, price in data:
            msg += f"{hour:02d}:00 {round(price, 3)}\n"
        notifier.send_message(msg)
        fetched_today = True
        last_delivery_date_sent = delivery_date
    except requests.RequestException as e:
        print(f"Error fetching site: {e}")
        fetched_today = False
        time.sleep(300)
    except Exception as e:
        print(f"Error processing report: {e}")
        fetched_today = False
        time.sleep(300)

def schedule_fetch():
    while True:
        now = datetime.now()
        target_time = now.replace(
            hour=FETCH_TIME["hour"], minute=FETCH_TIME["minute"], second=0, microsecond=0
        )
        print(now, target_time, fetched_today)
        if now > target_time and fetched_today:  # If today's fetch time has passed, schedule for tomorrow
            target_time += timedelta(days=1)
        time_until_fetch = (target_time - now).total_seconds()
        
        print(f"Next fetch scheduled at: {target_time}")
        if time_until_fetch>0: time.sleep(time_until_fetch)  # Wait until the next fetch time
        fetch_site()  # Perform the fetch


if __name__ == "__main__":
    schedule_fetch()
