import http.client
import json
import os
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

API_HOST = "api-lfr.littlelives.com"
API_PATH = "/v2/graphql"
BEARER_TOKEN = "YOUR_BEARER_TOKEN_HERE"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
SAVE_ROOT = "data"
OFFSET_FILE = "last_offset.txt"
ENV_FILE = ".env"
LIMIT = 20

VARIABLES = {
    "limit": LIMIT,
    "offset": 0,
    "studentIds": ["6525201b-00b8-48fb-83f0-4567ac1801d9"],
}

QUERY = """
query Portfolio($studentIds: [String], $offset: Int, $limit: Int) {
  portfolio(studentIds: $studentIds, offset: $offset, limit: $limit) {
    __typename
    createdAt
    files {
      __typename
      sourceUrl
      videoUrl
    }
  }
}
"""


def load_env():
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    key, value = line.split("=", 1)
                    os.environ[key.strip()] = value.strip()


def get_filename(url):
    if not url:
        return None
    name = os.path.basename(urlparse(url).path)
    if name.endswith(".JPEG"):
        name = name[:-5] + ".jpeg"
    return name


def download_media(url, folder_path, user_agent):
    filename = get_filename(url)
    if not filename:
        return False

    file_path = folder_path / filename
    if file_path.exists():
        return False

    try:
        req = urllib.request.Request(url, headers={"User-Agent": user_agent})
        with urllib.request.urlopen(req, timeout=15) as response:
            with open(file_path, "wb") as f:
                f.write(response.read())
        print(f"  [OK] {filename}")
        return True
    except Exception as e:
        print(f"  [Error] {filename}: {e}")
        return False


def load_last_offset():
    if os.path.exists(OFFSET_FILE):
        try:
            with open(OFFSET_FILE, "r") as f:
                return int(f.read().strip())
        except:
            return 0
    return 0


def save_offset(offset):
    with open(OFFSET_FILE, "w") as f:
        f.write(str(offset))


def main():
    load_env()
    bearer_token = os.environ["BEARER_TOKEN"]
    if not bearer_token:
        print("Error: BEARER_TOKEN not found in environment.")
        return

    headers = {
        "Authorization": f"Bearer {bearer_token}",
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }

    offset = load_last_offset()
    total_new = 0

    try:
        while True:
            print(f"Offset: {offset}")
            save_offset(offset)
            VARIABLES["offset"] = offset
            payload = {
                "operationName": "Portfolio",
                "query": QUERY,
                "variables": VARIABLES,
            }

            conn = http.client.HTTPSConnection(API_HOST)
            try:
                conn.request(
                    "POST", API_PATH, body=json.dumps(payload), headers=headers
                )
                res = conn.getresponse()
                raw_data = res.read().decode()
                data = json.loads(raw_data)
            except (http.client.RemoteDisconnected, ConnectionResetError) as _e:
                print(f"Server closed connection at offset {offset}. Retrying in 5s...")
                time.sleep(5)
                continue
            finally:
                conn.close()

            items = data.get("data", {}).get("portfolio", [])
            if not items:
                print("No more items found.")
                break

            for item in items:
                raw_date = item.get("createdAt")
                try:
                    date_str = raw_date.split(" GMT")[0]
                    dt = datetime.strptime(date_str, "%a %b %d %Y %H:%M:%S")
                    year_folder = dt.strftime("%Y")
                    month_folder = dt.strftime("%m")
                    day_folder = dt.strftime("%Y-%m-%d")
                    target_path = (
                        Path(SAVE_ROOT) / year_folder / month_folder / day_folder
                    )
                except:
                    target_path = Path(SAVE_ROOT) / "unknown"

                target_path.mkdir(parents=True, exist_ok=True)

                for f in item.get("files", []):
                    if f.get("__typename") == "StudentMediaFile":
                        media_url = f.get("videoUrl") or f.get("sourceUrl")
                        if media_url:
                            if download_media(media_url, target_path, USER_AGENT):
                                total_new += 1

            offset += LIMIT
            time.sleep(0.3)

    except Exception as e:
        print(f"Critical error: {e}")
        save_offset(offset)
    finally:
        print(f"Process stopped at offset: {offset}")
        print(f"Total new files: {total_new}")


if __name__ == "__main__":
    main()
