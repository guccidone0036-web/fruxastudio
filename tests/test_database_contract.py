import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SQL = (ROOT / "supabase" / "migrations" / "20261210_fruxa_core.sql").read_text(encoding="utf-8")


class DatabaseContractTests(unittest.TestCase):
    def test_plan_limits_match_product_terms(self):
        self.assertIn("when 'free' then 300", SQL)
        self.assertIn("when 'basic' then 3600", SQL)
        self.assertIn("when 'premium' then 8400", SQL)
        self.assertIn("free_seconds_used", SQL)\n        self.assertIn("device_free_usage", SQL)\n        self.assertIn("free_device_lifetime_audio_quota_exceeded", SQL)\n        self.assertIn("claim_fruxa_device", SQL)\n        self.assertIn("device_hash = p_device_hash", SQL)

    def test_compute_pause_is_25_usd_and_not_claimed_as_provider_hard_cap(self):
        self.assertIn("default 25.000000", SQL)
        self.assertIn("not a provider-side billing hard cap", SQL)

    def test_user_tables_have_rls_and_server_only_writes(self):
        for table in ("profiles", "monthly_usage", "generation_jobs", "compute_budget"):
            self.assertIn("alter table public." + table + " enable row level security", SQL)
        self.assertIn("to service_role", SQL)
        self.assertIn("from public, anon, authenticated", SQL)


if __name__ == "__main__":
    unittest.main()
