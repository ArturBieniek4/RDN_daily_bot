from datetime import date, datetime, timedelta
from io import BytesIO

import requests
import holidays
import time
import openpyxl

import dotenv
from telegram_notifier import Notifier

dotenv.load_dotenv()
notifier = Notifier()

TARGET_URL_TEMPLATE = (
    "https://tge.pl/pub/TGE/A_SDAC%20{year}/RDN/"
    "Raport_RDN_dzie_dostawy_delivery_day_{year}_{month:02d}_{day:02d}.xlsx"
)
FETCH_TIME = {"hour": 11, "minute": 5}  # Fetch every day at 11:05
fetched_today = False
last_delivery_date_sent = None


def calcprice(row, dt):
    G13_LOW = 0.0349
    G13_MED = 0.1883
    G13_HIGH = 0.3332
    winter = dt.month>=10 and dt.month <=3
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

def _download_latest_report(last_delivery_date_sent):
    today = date.today()
    tomorrow = today + timedelta(days=1)

    url = TARGET_URL_TEMPLATE.format(
        year=tomorrow.year, month=tomorrow.month, day=tomorrow.day
    )
    try:
        response = requests.get(url, timeout=20)
        if response.status_code == 200:
            return response.content
    except requests.RequestException:
        pass

    if last_delivery_date_sent == today:
        raise requests.HTTPError("No report available for the recent dates")

    url = TARGET_URL_TEMPLATE.format(
        year=today.year, month=today.month, day=today.day
    )
    try:
        response = requests.get(url, timeout=20)
        if response.status_code == 200:
            return response.content
    except requests.RequestException:
        pass

    raise requests.HTTPError("No report available for the recent dates")


def _parse_report(content: bytes):
    workbook = openpyxl.load_workbook(BytesIO(content), data_only=True)
    sheet = workbook["WYNIKI"]
    hourly_data = []
    delivery_date = None
    for row in sheet.iter_rows(values_only=True):
        code = row[1]
        price = row[3]
        if isinstance(code, str) and "_H" in code and isinstance(price, (int, float)):
            try:
                delivery_str, hour_code = code.split("_H")
                delivery_candidate = datetime.strptime(delivery_str, "%d-%m-%y").date()
                hour = int(hour_code) - 1
            except (ValueError, TypeError):
                continue
            delivery_date = delivery_candidate
            hourly_data.append((hour, float(price)))
    if delivery_date is None or not hourly_data:
        raise ValueError("Could not parse hourly data from report")
    hourly_data.sort(key=lambda item: item[0])
    return delivery_date, hourly_data


def fetch_site():
    global fetched_today, last_delivery_date_sent
    try:
        report_content = _download_latest_report(last_delivery_date_sent)
        delivery_date, hourly_prices = _parse_report(report_content)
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
