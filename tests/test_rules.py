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
        # 完整 URL 规则按字符串直接替换，不再校验协议是否一致
        self.assertEqual(Rule(from_addr="https://a.test", to_addr="http://b.test").problem(), "")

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
        _scheme, host, port, path, rule = apply_rules(rules, "https", "a.test", 443, "")
        self.assertEqual((host, port, rule.to_addr), ("first.test", 443, "first.test"))

    def test_wildcard_and_port(self):
        rules = [Rule(from_addr="*.xethub.hf.co", to_addr="127.0.0.1:9000")]
        _scheme, host, port, _path, rule = apply_rules(rules, "https", "cas-bridge.xethub.hf.co", 443, "")
        self.assertEqual((host, port), ("127.0.0.1", 9000))
        self.assertIsNotNone(rule)

    def test_no_match_keeps_original(self):
        _scheme, host, port, path, rule = apply_rules([], "https", "a.test", 443, "/x")
        self.assertEqual((host, port, path), ("a.test", 443, "/x"))
        self.assertIsNone(rule)

    def test_dest_port_kept_when_missing(self):
        rules = [Rule(from_addr="a.test:8443", to_addr="b.test")]
        _scheme, host, port, _path, _rule = apply_rules(rules, "https", "a.test", 8443, "")
        self.assertEqual((host, port), ("b.test", 8443))

    def test_url_literal_replacement_examples(self):
        cases = [
            (
                "https://github.com/",
                "https://gh-proxy.org/https://github.com/",
                "/xxx",
                "https://gh-proxy.org/https://github.com/xxx",
            ),
            (
                "https://github.com",
                "https://gh-proxy.org/https://github.com/",
                "/xxx",
                "https://gh-proxy.org/https://github.com//xxx",
            ),
            (
                "https://github.com/",
                "https://gh-proxy.org/https://github.com",
                "/xxx",
                "https://gh-proxy.org/https://github.comxxx",
            ),
            (
                "https://github.com",
                "https://gh-proxy.org",
                "/xxx",
                "https://gh-proxy.org/xxx",
            ),
            (
                "https://github.com",
                "https://gh-proxy.org",
                "/a/b?x=1",
                "https://gh-proxy.org/a/b?x=1",
            ),
        ]
        for from_addr, to_addr, path, expected in cases:
            scheme, host, port, new_path, rule = apply_rules(
                [Rule(from_addr=from_addr, to_addr=to_addr)], "https", "github.com", 443, path
            )
            self.assertIsNotNone(rule, from_addr)
            self.assertEqual(format_address(scheme, host, port, new_path), expected)

    def test_url_rule_is_literal_and_drops_scheme_validation(self):
        rule = Rule(from_addr="https://github.com", to_addr="http://mirror.test")
        scheme, host, port, new_path, matched = apply_rules([rule], "https", "github.com", 443, "/x")
        self.assertIsNotNone(matched)
        self.assertEqual((scheme, host, port, new_path), ("http", "mirror.test", 80, "/x"))

    def test_url_rule_requires_scheme(self):
        rule = Rule(from_addr="https://github.com", to_addr="https://mirror.test")
        _scheme, host, _port, _path, matched = apply_rules([rule], "http", "github.com", 80, "/x")
        self.assertIsNone(matched)
        self.assertEqual(host, "github.com")

    def test_url_rule_without_scheme_in_target_uses_original_scheme(self):
        rule = Rule(from_addr="https://github.com", to_addr="mirror.test")
        scheme, host, port, new_path, matched = apply_rules([rule], "https", "github.com", 443, "/x")
        self.assertIsNotNone(matched)
        self.assertEqual((scheme, host, port, new_path), ("https", "mirror.test", 443, "/x"))

    def test_url_rule_in_tunnel_only_when_no_path_prefix(self):
        with_prefix = Rule(from_addr="https://github.com", to_addr="https://gh-proxy.org/https://github.com")
        _scheme, host, _port, _path, matched = apply_rules([with_prefix], "https", "github.com", 443, "", tunnel=True)
        self.assertIsNone(matched)
        self.assertEqual(host, "github.com")

        host_only = Rule(from_addr="https://github.com", to_addr="https://gh-proxy.org")
        _scheme, host, port, _path, matched = apply_rules([host_only], "https", "github.com", 443, "", tunnel=True)
        self.assertIsNotNone(matched)
        self.assertEqual((host, port), ("gh-proxy.org", 443))


class FormatTests(unittest.TestCase):
    def test_default_ports(self):
        self.assertEqual(format_address("https", "a.test", 443), "https://a.test")
        self.assertEqual(format_address("http", "a.test", 80, "/x"), "http://a.test/x")
        self.assertEqual(format_address("https", "a.test", 8443), "https://a.test:8443")


if __name__ == "__main__":
    unittest.main()
