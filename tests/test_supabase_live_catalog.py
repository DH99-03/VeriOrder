import unittest
from decimal import Decimal

from tests.live_supabase import dev_client, skip_unless_live
from vibecoding_project.adapters.supabase_catalog import load_catalog_from_db, load_settings_from_db


@skip_unless_live
class LiveCatalogTest(unittest.TestCase):
    def test_seeded_catalog_and_settings_load_and_convert(self):
        client = dev_client()
        catalog = load_catalog_from_db(client)
        self.assertGreater(len(catalog.products), 0)
        self.assertGreater(len(catalog.customers), 0)
        self.assertTrue(all(p.units[p.base_unit] == 1 for p in catalog.products))
        self.assertEqual(load_settings_from_db(client).tolerance_pct, Decimal("10"))


if __name__ == "__main__":
    unittest.main()
