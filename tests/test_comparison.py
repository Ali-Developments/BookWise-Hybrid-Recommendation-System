"""Check shared ranking metric denominators and empty-result behavior."""

import unittest

from src.evaluation.comparison import ranking_metrics


class RankingMetricsTests(unittest.TestCase):
    def test_short_and_empty_results_use_fixed_k_and_all_requests(self):
        result = ranking_metrics([["hit"], []], [{"hit", "miss"}, {"other"}], 10, k=2)
        self.assertEqual(result["precision"], .25)
        self.assertEqual(result["recall"], .25)
        self.assertEqual(result["map"], .25)
        self.assertAlmostEqual(result["ndcg"], 0.3065735963827292)
        self.assertEqual(result["catalog_coverage"], .1)
        self.assertEqual(result["request_coverage"], .5)
        self.assertEqual(result["mean_count"], .5)

    def test_duplicate_candidate_fails(self):
        with self.assertRaises(AssertionError):
            ranking_metrics([["hit", "hit"]], [{"hit"}], 10)
