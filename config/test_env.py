"""
Automatic tests for the list-of-networks setting reader in config/env.py (used for OPSDESK_TRUSTED_PROXIES).

Run with:  python manage.py test config.test_env -v 2
"""

import ipaddress
from unittest import mock

from django.test import SimpleTestCase

from . import env


class IpNetworkSettingTests(SimpleTestCase):
    NAME = "OPSDESK_TEST_NETWORKS"

    def read(self, value):
        with mock.patch.dict("os.environ", {self.NAME: value} if value is not None else {}, clear=False):
            if value is None:
                import os

                os.environ.pop(self.NAME, None)
            return env.get_ip_networks(self.NAME)

    def test_not_set_means_an_empty_list(self):
        self.assertEqual(self.read(None), [])
        self.assertEqual(self.read(""), [])

    def test_addresses_and_networks_are_read(self):
        got = self.read("127.0.0.1, 10.0.0.0/8 ,::1")
        self.assertEqual(
            got,
            [ipaddress.ip_network("127.0.0.1/32"), ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("::1/128")],
        )

    def test_host_bits_in_a_network_are_accepted(self):
        self.assertEqual(self.read("10.1.2.3/8"), [ipaddress.ip_network("10.0.0.0/8")])

    def test_something_that_is_not_an_address_stops_the_start_with_a_clear_message(self):
        with self.assertRaises(env.EnvError) as caught:
            self.read("127.0.0.1, banana")
        self.assertIn(self.NAME, str(caught.exception))
        self.assertIn("banana", str(caught.exception))
