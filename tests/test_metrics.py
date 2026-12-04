import unittest

from metrics.report import compute_metrics


class MetricsTests(unittest.TestCase):
    def test_metrics_account_for_approval_delay_and_labeled_detections(self):
        events = [
            {
                "event": "drift_detected",
                "drift_started_at": "2026-01-01T00:00:00Z",
                "detected_at": "2026-01-01T00:00:10Z",
            },
            {
                "event": "drift_assessment",
                "detected": True,
                "ground_truth_drift": True,
            },
            {
                "event": "drift_assessment",
                "detected": True,
                "ground_truth_drift": False,
            },
            {
                "event": "remediation_completed",
                "success": True,
                "started_at": "2026-01-01T00:00:00Z",
                "completed_at": "2026-01-01T00:01:00Z",
                "approval_requested_at": "2026-01-01T00:00:10Z",
                "approval_granted_at": "2026-01-01T00:00:40Z",
                "eligible_changes": 4,
                "automated_changes": 3,
            },
        ]

        result = compute_metrics(events)

        self.assertEqual(result["mttd_seconds"], 10.0)
        self.assertEqual(result["mttr_with_approval_seconds"], 60.0)
        self.assertEqual(result["mttr_without_approval_seconds"], 30.0)
        self.assertEqual(result["detection"]["precision"], 0.5)
        self.assertEqual(result["automation_coverage"], 0.75)
