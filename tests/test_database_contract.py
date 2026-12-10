import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SQL = (ROOT / "supabase" / "migrations" / "20261210_fruxa_core.sql").read_text(encoding="utf-8")


class DatabaseContractTests(unittest.TestCase):
    def test_plan_limits_match_product_terms(self):
        self.assertIn("when 'free' then 120", SQL)
        self.assertIn("when 'basic' then 3600", SQL)
        self.assertIn("when 'premium' then 8400", SQL)
        self.assertIn("device_free_usage", SQL)
        self.assertIn("free_device_lifetime_audio_quota_exceeded", SQL)
        self.assertIn("claim_fruxa_device", SQL)
        self.assertIn("device_hash = p_device_hash", SQL)
        self.assertIn("billing_alert_sent_at", SQL)
        self.assertIn("manual_enabled boolean not null default false", SQL)
        self.assertIn("compute_manually_disabled", SQL)
        self.assertIn("billing_pause_reason", SQL)
        self.assertIn("last_seen_at", SQL)
        self.assertIn("email text", SQL)

    def test_compute_pause_is_25_usd_and_not_claimed_as_provider_hard_cap(self):
        self.assertIn("default 25.000000", SQL)
        self.assertIn("not a provider-side billing hard cap", SQL)

    def test_user_tables_have_rls_and_server_only_writes(self):
        for table in ("profiles", "monthly_usage", "generation_jobs", "compute_budget", "device_free_usage"):
            self.assertIn("alter table public." + table + " enable row level security", SQL)
        self.assertIn("to service_role", SQL)
        self.assertIn("from public, anon, authenticated", SQL)


if __name__ == "__main__":
    unittest.main()
