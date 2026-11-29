import socket
import unittest
from unittest.mock import MagicMock

import requests

from utility.roku import RokuError, discover, launch, safe_host

APPS = b'<apps><app id="837">YouTube</app><app id="195316">YouTube TV</app><app id="34376">ESPN</app></apps>'
INFO = b'<device-info><user-device-name>Living Room</user-device-name><model-name>Roku Ultra</model-name></device-info>'


def response(content=b'', status=200):
    value = MagicMock(content=content, status_code=status)
    value.raise_for_status.side_effect = None if status == 200 else requests.HTTPError()
    return value


class RokuTests(unittest.TestCase):
    def test_only_private_lan_addresses_are_contacted(self):
        self.assertEqual(safe_host(' 192.168.1.40 '), '192.168.1.40')
        for host in ('8.8.8.8', '127.0.0.1', '169.254.1.1', 'roku.local', '', None):
            with self.assertRaises(RokuError):
                safe_host(host)

    def test_launch_finds_the_app_id_by_name(self):
        post = MagicMock(return_value=response())
        self.assertEqual(launch('10.0.0.5', 'youtube_tv', get=lambda *a, **k: response(APPS), post=post), 'YouTube TV')
        self.assertEqual(post.call_args.args[0], 'http://10.0.0.5:8060/launch/195316')

    def test_launch_reports_a_missing_app(self):
        with self.assertRaisesRegex(RokuError, 'Peacock TV isn’t installed'):
            launch('10.0.0.5', 'peacock', get=lambda *a, **k: response(APPS), post=MagicMock())

    def test_discovery_reads_ssdp_locations_and_names_devices(self):
        sock = MagicMock()
        sock.__enter__.return_value = sock
        sock.recvfrom.side_effect = [(b'HTTP/1.1 200 OK\r\nLOCATION: http://192.168.1.40:8060/\r\n', None), socket.timeout()]
        devices = discover(sock_factory=lambda *a: sock, get=lambda *a, **k: response(INFO))
        self.assertEqual(devices, [dict(host='192.168.1.40', name='Living Room', model='Roku Ultra', tv=False)])


if __name__ == '__main__':
    unittest.main()
