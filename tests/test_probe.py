import unittest

from probe import (
    Endpoint,
    ProbeError,
    Report,
    Sample,
    build_payload,
    parse_endpoints,
)


class ParseEndpointsTest(unittest.TestCase):
    def test_label_and_url(self):
        endpoints = parse_endpoints("main http://127.0.0.1:8545\n")
        self.assertEqual(endpoints[0].label, "main")
        self.assertEqual(endpoints[0].url, "http://127.0.0.1:8545")

    def test_bare_url_gets_generated_label(self):
        endpoints = parse_endpoints("http://127.0.0.1:8546\n")
        self.assertEqual(endpoints[0].label, "endpoint-1")

    def test_comments_and_blanks_are_skipped(self):
        text = "# nodes\n\nmain http://127.0.0.1:8545\n"
        self.assertEqual(len(parse_endpoints(text)), 1)

    def test_empty_file_is_rejected(self):
        with self.assertRaises(ProbeError):
            parse_endpoints("# nothing here\n")

    def test_non_http_scheme_is_rejected(self):
        with self.assertRaises(ProbeError):
            parse_endpoints("main ws://127.0.0.1:8545\n")


class ReportStatsTest(unittest.TestCase):
    def make_report(self):
        report = Report(Endpoint("main", "http://127.0.0.1:8545"))
        report.add(Sample(10.0, 100))
        report.add(Sample(20.0, 104))
        report.add(Sample(30.0, 102))
        return report

    def test_median(self):
        self.assertEqual(self.make_report().median_ms(), 20.0)

    def test_best_block(self):
        self.assertEqual(self.make_report().best_block(), 104)

    def test_spread(self):
        self.assertEqual(self.make_report().spread_ms(), 20.0)

    def test_failures_are_excluded(self):
        report = self.make_report()
        report.add(Sample(1.0, None, "timeout"))
        self.assertEqual(len(report.failures), 1)
        self.assertEqual(report.median_ms(), 20.0)

    def test_empty_report_has_no_stats(self):
        report = Report(Endpoint("main", "http://127.0.0.1:8545"))
        self.assertIsNone(report.median_ms())
        self.assertIsNone(report.best_block())


class PayloadTest(unittest.TestCase):
    def test_payload_shape(self):
        payload = build_payload("eth_blockNumber", 7)
        self.assertEqual(payload["jsonrpc"], "2.0")
        self.assertEqual(payload["id"], 7)
        self.assertEqual(payload["params"], [])


if __name__ == "__main__":
    unittest.main()
