"""规则解析与匹配的单元测试。"""

import unittest

from urlmapper.rules import (
    AddressError,
    Rule,
    apply_rules,
    format_address,
    host_matches,
    parse_endpoint,
    split_host_port,
)


class ParseEndpointTests(unittest.TestCase):
    def test_bare_host(self):
        endpoint = parse_endpoint("cas-bridge.xethub.hf.co")
        self.assertEqual(endpoint.host, "cas-bridge.xethub.hf.co")
        self.assertIsNone(endpoint.port)
        self.assertEqual(endpoint.path, "")
        self.assertEqual(endpoint.scheme, "")

    def test_host_with_port(self):
        endpoint = parse_endpoint("127.0.0.1:8899")
        self.assertEqual(endpoint.host, "127.0.0.1")
        self.assertEqual(endpoint.port, 8899)

    def test_full_url(self):
        endpoint = parse_endpoint("https://example.com:8443/v1/files?token=abc")
        self.assertEqual(endpoint.scheme, "https")
        self.assertEqual(endpoint.host, "example.com")
        self.assertEqual(endpoint.port, 8443)
        self.assertEqual(endpoint.path, "/v1/files?token=abc")

    def test_wildcard_host(self):
        self.assertTrue(host_matches("*.xethub.hf.co", "cas-bridge.xethub.hf.co"))
        self.assertFalse(host_matches("*.xethub.hf.co", "example.com"))
        self.assertTrue(host_matches("CAS-BRIDGE.xethub.hf.co", "cas-bridge.xethub.hf.co"))

    def test_regex_host(self):
        self.assertTrue(host_matches(r"re:^(.+\.)?xethub\.hf\.co$", "cas-bridge.xethub.hf.co"))
        self.assertFalse(host_matches(r"re:^(.+\.)?xethub\.hf\.co$", "hf.co"))

    def test_ipv6(self):
        self.assertEqual(split_host_port("[::1]:8080"), ("::1", 8080))
        endpoint = parse_endpoint("http://[::1]:8080/path")
        self.assertEqual(endpoint.host, "::1")
        self.assertEqual(endpoint.port, 8080)

    def test_bad_scheme(self):
        with self.assertRaises(AddressError):
            parse_endpoint("ftp://example.com/file")

    def test_empty(self):
        with self.assertRaises(AddressError):
            parse_endpoint("   ")


class RuleTests(unittest.TestCase):
    def test_problem_empty_target(self):
        self.assertTrue(Rule(from_addr="a.test", to_addr="").problem())

    def test_problem_wildcard_target(self):
        self.assertTrue(Rule(from_addr="a.test", to_addr="*.b.test").problem())

    def test_problem_scheme_mismatch(self):
        self.assertTrue(Rule(from_addr="https://a.test", to_addr="http://b.test").problem())

    def test_valid(self):
        self.assertEqual(Rule(from_addr="https://a.test", to_addr="b.test").problem(), "")

    def test_matches_host_and_port(self):
        rule = Rule(from_addr="cas-bridge.xethub.hf.co:8443", to_addr="mirror.test")
        self.assertTrue(rule.matches("cas-bridge.xethub.hf.co", 8443))
        self.assertFalse(rule.matches("cas-bridge.xethub.hf.co", 443))
        self.assertFalse(rule.matches("other.test", 8443))

    def test_path_rule_requires_mitm_path(self):
        rule = Rule(from_addr="https://a.test/v1/", to_addr="https://b.test/mirror/")
        self.assertFalse(rule.matches("a.test", 443, ""))  # 隧道模式看不到路径
        self.assertTrue(rule.matches("a.test", 443, "/v1/file.bin"))

    def test_rewrite_prefix(self):
        rule = Rule(from_addr="https://a.test/v1/", to_addr="https://b.test/mirror/")
        self.assertEqual(
            rule.rewrite("a.test", 443, "/v1/file.bin"),
            ("b.test", 443, "/mirror/file.bin"),
        )

    def test_disabled_rule_not_matched(self):
        rule = Rule(from_addr="a.test", to_addr="b.test", enabled=False)
        self.assertFalse(rule.matches("a.test", 443))


class ApplyRulesTests(unittest.TestCase):
    def test_first_match_wins(self):
        rules = [
            Rule(from_addr="a.test", to_addr="first.test"),
            Rule(from_addr="a.test", to_addr="second.test"),
        ]
        host, port, path, rule = apply_rules(rules, "a.test", 443, "")
        self.assertEqual((host, port, rule.to_addr), ("first.test", 443, "first.test"))

    def test_wildcard_and_port(self):
        rules = [Rule(from_addr="*.xethub.hf.co", to_addr="127.0.0.1:9000")]
        host, port, _path, rule = apply_rules(rules, "cas-bridge.xethub.hf.co", 443, "")
        self.assertEqual((host, port), ("127.0.0.1", 9000))
        self.assertIsNotNone(rule)

    def test_no_match_keeps_original(self):
        host, port, path, rule = apply_rules([], "a.test", 443, "/x")
        self.assertEqual((host, port, path), ("a.test", 443, "/x"))
        self.assertIsNone(rule)

    def test_dest_port_kept_when_missing(self):
        rules = [Rule(from_addr="a.test:8443", to_addr="b.test")]
        host, port, _path, _rule = apply_rules(rules, "a.test", 8443, "")
        self.assertEqual((host, port), ("b.test", 8443))


class FormatTests(unittest.TestCase):
    def test_default_ports(self):
        self.assertEqual(format_address("https", "a.test", 443), "https://a.test")
        self.assertEqual(format_address("http", "a.test", 80, "/x"), "http://a.test/x")
        self.assertEqual(format_address("https", "a.test", 8443), "https://a.test:8443")


if __name__ == "__main__":
    unittest.main()
