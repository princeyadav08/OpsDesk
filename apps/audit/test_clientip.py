"""
Automatic tests for the visitor's address behind a proxy (OPSDESK_TRUSTED_PROXIES).

Run with:  python manage.py test apps.audit.test_clientip -v 2
The rule: X-Forwarded-For is believed only when the connection comes from a trusted proxy, and only the part
the trusted proxies added (read from the right). A visitor can write anything at the left end.
"""

import ipaddress

from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse

from . import test_audit
from .clientip import is_trusted, parse_address, resolve_client_ip
from .events import client_ip
from .models import Action


def nets(*items):
    return [ipaddress.ip_network(item, strict=False) for item in items]


class ResolveTests(SimpleTestCase):
    LOCAL = nets("127.0.0.1")

    def test_no_trusted_proxy_means_the_header_is_ignored(self):
        self.assertEqual(resolve_client_ip("10.1.2.3", "8.8.8.8", []), "10.1.2.3")

    def test_a_trusted_proxy_tells_the_visitor_address(self):
        self.assertEqual(resolve_client_ip("127.0.0.1", "203.0.113.7", self.LOCAL), "203.0.113.7")

    def test_an_untrusted_connection_cannot_set_the_header(self):
        self.assertEqual(resolve_client_ip("198.51.100.9", "203.0.113.7", self.LOCAL), "198.51.100.9")

    def test_a_forged_left_end_is_never_reached(self):
        # the visitor sent "1.2.3.4"; the proxy added the real address 203.0.113.7 at the right
        self.assertEqual(resolve_client_ip("127.0.0.1", "1.2.3.4, 203.0.113.7", self.LOCAL), "203.0.113.7")

    def test_several_trusted_proxies_are_skipped_from_the_right(self):
        trusted = nets("127.0.0.1", "10.0.0.0/8")
        self.assertEqual(resolve_client_ip("127.0.0.1", "9.9.9.9, 203.0.113.7, 10.0.0.5", trusted), "203.0.113.7")

    def test_no_header_gives_the_connection_address(self):
        self.assertEqual(resolve_client_ip("127.0.0.1", "", self.LOCAL), "127.0.0.1")

    def test_a_header_that_is_not_an_address_is_not_believed(self):
        self.assertEqual(resolve_client_ip("127.0.0.1", "203.0.113.7, banana", self.LOCAL), "127.0.0.1")

    def test_a_list_of_only_trusted_proxies_gives_the_connection_address(self):
        trusted = nets("127.0.0.1", "10.0.0.0/8")
        self.assertEqual(resolve_client_ip("127.0.0.1", "10.0.0.7, 10.0.0.5", trusted), "127.0.0.1")

    def test_spaces_and_empty_parts_are_fine(self):
        self.assertEqual(resolve_client_ip("127.0.0.1", "  203.0.113.7 ,  ", self.LOCAL), "203.0.113.7")

    def test_ipv6_visitors_and_ipv6_proxy_networks(self):
        trusted = nets("::1", "fd00::/8")
        self.assertEqual(resolve_client_ip("::1", "2001:db8::1", trusted), "2001:db8::1")
        self.assertEqual(resolve_client_ip("fd00::5", "2001:db8::1", trusted), "2001:db8::1")

    def test_an_ipv4_address_written_as_ipv6_is_the_same_address(self):
        self.assertEqual(resolve_client_ip("::ffff:127.0.0.1", "203.0.113.7", self.LOCAL), "203.0.113.7")
        self.assertEqual(parse_address("::ffff:10.1.2.3"), ipaddress.ip_address("10.1.2.3"))

    def test_a_bad_connection_address_gives_none(self):
        self.assertIsNone(resolve_client_ip("not an address", "8.8.8.8", self.LOCAL))
        self.assertIsNone(resolve_client_ip("", "", self.LOCAL))

    def test_is_trusted_does_not_mix_ip_versions(self):
        self.assertFalse(is_trusted(ipaddress.ip_address("::1"), nets("127.0.0.1")))
        self.assertTrue(is_trusted(ipaddress.ip_address("10.9.9.9"), nets("10.0.0.0/8")))


class ClientIpSettingTests(SimpleTestCase):
    def request(self, remote, forwarded):
        return RequestFactory().get("/", REMOTE_ADDR=remote, HTTP_X_FORWARDED_FOR=forwarded)

    def test_the_setting_decides(self):
        request = self.request("127.0.0.1", "203.0.113.7")
        with override_settings(TRUSTED_PROXIES=[]):
            self.assertEqual(client_ip(request), "127.0.0.1")
        with override_settings(TRUSTED_PROXIES=nets("127.0.0.1")):
            self.assertEqual(client_ip(request), "203.0.113.7")

    def test_without_a_request_there_is_no_address(self):
        with override_settings(TRUSTED_PROXIES=nets("127.0.0.1")):
            self.assertIsNone(client_ip(None))


class ActivityLogAddressTests(test_audit.AuditTestCase):
    """The address written in the activity log follows the same rule."""

    def wrong_sign_in(self):
        self.client.post(
            reverse("login"),
            {"username": self.asha.username, "password": "wrong-" + self.give_password(self.asha)},
            REMOTE_ADDR="127.0.0.1",
            HTTP_X_FORWARDED_FOR="203.0.113.9",
        )
        return self.events(Action.LOGIN_FAILED).latest("pk")

    def test_the_log_keeps_the_proxy_address_when_no_proxy_is_trusted(self):
        with override_settings(TRUSTED_PROXIES=[]):
            self.assertEqual(self.wrong_sign_in().ip_address, "127.0.0.1")

    def test_the_log_keeps_the_visitor_address_behind_a_trusted_proxy(self):
        with override_settings(TRUSTED_PROXIES=nets("127.0.0.1")):
            self.assertEqual(self.wrong_sign_in().ip_address, "203.0.113.9")
