"""Link this Mac to Courtside's cloud server (deploy/cloud), so the TV and phone work while the Mac is off.

    venv/bin/python -m utility.cloud_link https://<name>.duckdns.org <access-key>

Checks the server answers with that key, saves both in .local/cloud.json (git-ignored), gives them to the TV app
over ADB (it switches to the cloud whenever the Mac is off), and prints the link to open on the phone.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

from utility import tv_app


def check(url, key, timeout=20):
    """Raise unless the server answers the health check and accepts the key."""
    with urllib.request.urlopen(f"{url}/api/health", timeout=timeout) as response:
        if json.load(response).get("ok") is not True:
            raise ValueError("That address isn’t a Courtside server")
    request = urllib.request.Request(f"{url}/api/games/calendar", headers={"X-Courtside-Key": key})
    try:
        urllib.request.urlopen(request, timeout=timeout).close()
    except urllib.error.HTTPError as error:
        raise ValueError("The server didn’t accept that access key" if error.code == 401 else f"The server answered {error.code}") from None


def save(url, key):
    tv_app.CLOUD.parent.mkdir(parents=True, exist_ok=True)
    tv_app.CLOUD.write_text(json.dumps({"url": url, "key": key}))
    tv_app.CLOUD.chmod(0o600)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url", help="https://<name>.duckdns.org")
    parser.add_argument("key", help="the access key setup.sh printed")
    args = parser.parse_args(argv)
    url = args.url.rstrip("/")
    if not url.startswith("https://"):
        sys.exit("The address must start with https://")
    try:
        check(url, args.key)
    except (OSError, ValueError) as error:
        sys.exit(f"Couldn’t reach Courtside at {url}: {error}")
    save(url, args.key)
    print(f"Saved. The cloud server is {url}")
    try:
        tv_app.point_tv()
        print("The TV app now uses it whenever the Mac is off.")
    except Exception as error:  # noqa: BLE001 - the TV can be linked later from Settings
        print(f"The TV wasn’t updated ({error}). Do it later from Settings › Watch on your TV.")
    print(f"\nOn your phone, open:\n  {url}/pair?key={args.key}\nthen Share › Add to Home Screen.")


if __name__ == "__main__":
    main()
