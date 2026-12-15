import copy
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sulbi_site"))
import build  # noqa: E402

NOW = datetime(2026, 12, 15, 9, tzinfo=build.KST)


class SulbiTest(unittest.TestCase):
    def setUp(self):
        self.site, self.regions, self.cases = build.load_data()

    def render(self, site=None, regions=None, cases=None):
        return build.render(site or self.site, regions or self.regions,
                            self.cases if cases is None else cases, now=NOW)

    def test_only_ready_regions_get_pages_and_sitemap_entries(self):
        files, report = self.render()
        ready = {r["slug"] for r in report.ready}
        self.assertEqual(ready, {"paju-unjeong", "goyang-ilsanseo"})
        for r in self.regions:
            path = f'/areas/{r["slug"]}/'
            self.assertEqual(path in files, r["slug"] in ready, path)
            self.assertEqual(path in files["/sitemap.xml"], r["slug"] in ready, path)

    def test_draft_regions_are_listed_as_text_not_links(self):
        files, _ = self.render()
        self.assertIn(">마포구</span>", files["/"])
        self.assertNotIn("/areas/seoul-mapo/", files["/"])
        self.assertIn('href="/areas/paju-unjeong/"', files["/"])

    def test_region_without_cases_is_not_published(self):
        cases = [c for c in self.cases if c["region"] != "goyang-ilsanseo"]
        files, report = self.render(cases=cases)
        self.assertNotIn("/areas/goyang-ilsanseo/", files)
        draft = dict((r["slug"], p) for r, p in report.drafts)
        self.assertIn("실제 시공 사례", draft["goyang-ilsanseo"])

    def test_copied_region_text_is_flagged_as_similar(self):
        regions = copy.deepcopy(self.regions)
        by = {r["slug"]: r for r in regions}
        by["goyang-ilsanseo"]["intro"] = by["paju-unjeong"]["intro"]
        by["goyang-ilsanseo"]["local_notes"] = by["paju-unjeong"]["local_notes"]
        _, report = self.render(regions=regions)
        self.assertTrue(report.similar)

    def test_real_example_regions_are_not_similar(self):
        _, report = self.render()
        self.assertEqual(report.similar, [])

    def test_region_name_appears_in_title_once(self):
        files, _ = self.render()
        title = files["/areas/paju-unjeong/"].split("<title>")[1].split("</title>")[0]
        self.assertEqual(title.count("운정"), 1)

    def test_deploy_blocked_while_example_data_remains(self):
        site = copy.deepcopy(self.site)
        site.update(phone="010-0000-0000", base_url="https://YOUR-PROJECT.pages.dev", cf_project="YOUR-PROJECT")
        blockers = build.deploy_blockers(site, self.regions, self.cases)
        self.assertTrue(any("phone" in b for b in blockers))
        self.assertTrue(any("사례" in b for b in blockers))

    def test_deploy_allowed_once_data_is_real(self):
        site = copy.deepcopy(self.site)
        site.update(phone="010-1234-5678", base_url="https://real.pages.dev", cf_project="real")
        for s in site["services"]:
            s["prices_example"] = False
        regions = [{**r, "example": False} for r in self.regions]
        cases = [{**c, "example": False} for c in self.cases]
        self.assertEqual(build.deploy_blockers(site, regions, cases), [])

    def test_naver_worker_generated_only_when_configured(self):
        files, _ = self.render()
        self.assertNotIn("/_worker.js", files)
        site = copy.deepcopy(self.site)
        site["naver_verification"] = ["naver" + "a" * 32 + ".html"]
        files, _ = self.render(site=site)
        self.assertIn('["naver' + "a" * 32 + '.html"]', files["/_worker.js"])

    def test_bad_data_is_rejected(self):
        cases = copy.deepcopy(self.cases)
        cases[0]["region"] = "nowhere"
        with self.assertRaises(ValueError):
            build.validate(self.site, self.regions, cases)

    def test_404_is_noindex_and_not_in_sitemap(self):
        files, _ = self.render()
        self.assertIn('content="noindex', files["/404.html"])
        self.assertNotIn("404", files["/sitemap.xml"])


if __name__ == "__main__":
    unittest.main()
