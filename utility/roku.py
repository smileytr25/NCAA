"""Find Roku players on the local network and open a streaming app on one.

Uses Roku's External Control Protocol (ECP): SSDP discovery, ``/query/device-info``,
``/query/apps`` and ``POST /launch/<app id>`` on port 8060. App ids are read from the
device's own installed-app list by name, so nothing is hard-coded per channel. Only
private-network addresses are ever contacted. ECP opens the app; it has no way to
pick a specific recording inside it.
"""
import ipaddress
import re
import socket
import xml.etree.ElementTree as ET

import requests

PORT = 8060
TIMEOUT = 3
SEARCH = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\n'
          'ST: roku:ecp\r\nMX: 2\r\n\r\n')

# Courtside service id -> names the app goes by on Roku (first installed match wins).
APP_NAMES = {
    'youtube_tv': ['YouTube TV'],
    'espn': ['ESPN'],
    'fubo': ['Fubo', 'fuboTV', 'FuboTV'],
    'peacock': ['Peacock TV', 'Peacock'],
    'hbo_max': ['HBO Max', 'Max'],
    'paramount_plus': ['Paramount Plus', 'Paramount+'],
}


class RokuError(Exception):
    pass


def safe_host(host):
    """Return ``host`` when it is a private IPv4 address; raise otherwise (no requests leave the LAN)."""
    try:
        address = ipaddress.IPv4Address(str(host or '').strip())
    except ValueError:
        raise RokuError('Enter the Roku’s IP address, like 192.168.1.40') from None
    if not address.is_private or address.is_loopback or address.is_link_local:
        raise RokuError('Only Roku players on your home network can be controlled')
    return str(address)


def _url(host, path):
    return f'http://{safe_host(host)}:{PORT}{path}'


def device_info(host, get=requests.get):
    try:
        response = get(_url(host, '/query/device-info'), timeout=TIMEOUT)
        response.raise_for_status()
        root = ET.fromstring(response.content)
    except (requests.RequestException, ET.ParseError):
        raise RokuError(f'No Roku answered at {host}') from None
    text = lambda tag: (root.findtext(tag) or '').strip()  # noqa: E731
    name = text('user-device-name') or text('friendly-device-name') or text('model-name') or 'Roku'
    return dict(host=safe_host(host), name=name, model=text('model-name'), tv=text('is-tv') == 'true')


def discover(wait=2.5, sock_factory=socket.socket, get=requests.get):
    """Roku players that answer an SSDP search within ``wait`` seconds."""
    hosts = []
    with sock_factory(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
        sock.settimeout(wait)
        sock.sendto(SEARCH.encode(), ('239.255.255.250', 1900))
        try:
            while True:
                data, _ = sock.recvfrom(2048)
                match = re.search(r'(?im)^location:\s*http://([\d.]+):8060', data.decode(errors='ignore'))
                if match and match[1] not in hosts:
                    hosts.append(match[1])
        except socket.timeout:
            pass
    devices = []
    for host in hosts:
        try:
            devices.append(device_info(host, get=get))
        except RokuError:
            continue
    return devices


def installed_apps(host, get=requests.get):
    try:
        response = get(_url(host, '/query/apps'), timeout=TIMEOUT)
        response.raise_for_status()
        root = ET.fromstring(response.content)
    except (requests.RequestException, ET.ParseError):
        raise RokuError(f'No Roku answered at {host}') from None
    return {(app.text or '').strip(): app.get('id') for app in root.iter('app') if app.get('id')}


def launch(host, service, get=requests.get, post=requests.post):
    """Open ``service``'s app on the Roku at ``host``; returns the app name that was opened."""
    names = APP_NAMES.get(service)
    if not names:
        raise RokuError('That service can’t be opened on a Roku')
    apps = installed_apps(host, get=get)
    lowered = {name.lower(): (name, app_id) for name, app_id in apps.items()}
    found = next((lowered[name.lower()] for name in names if name.lower() in lowered), None)
    if not found:
        raise RokuError(f'{names[0]} isn’t installed on this Roku')
    try:
        response = post(_url(host, f'/launch/{found[1]}'), timeout=TIMEOUT)
        response.raise_for_status()
    except requests.RequestException:
        raise RokuError(f'The Roku didn’t open {found[0]}') from None
    return found[0]
