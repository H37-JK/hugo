import copy
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sulbi_site"))
import build  # noqa: E402

NOW = datetime(2026, 12, 15, 9, tzinfo=build.KST)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "sulbi"


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class SulbiTest(unittest.TestCase):
    def setUp(self):
        # 실제 site.json + 예시 지역·사례(테스트 전용 fixture)
        self.site, _, _ = build.load_data()
        self.regions, self.cases = fixture("regions.json"), fixture("cases.json")
        build.validate(self.site, self.regions, self.cases)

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
        regions = [{**r, "example": False} for r in self.regions]
        cases = [{**c, "example": False} for c in self.cases]
        self.assertEqual(build.deploy_blockers(site, regions, cases), [])

    def test_naver_worker_generated_only_when_configured(self):
        files, _ = self.render(site={**self.site, "naver_verification": []})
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


    def test_real_data_is_deployable(self):
        import area_pages
        site, regions, cases = build.load_data()
        self.assertEqual(build.deploy_blockers(site, regions, cases), [])
        files, report = build.render(site, regions, cases, now=NOW, areas=area_pages.load_areas(build.DATA))
        self.assertEqual(report.similar, [])
        for c in cases:     # 실제 사례는 사례 목록·사이트맵·연결된 동 페이지에 모두 나와야 함
            path = f'/cases/{c["slug"]}/'
            self.assertIn(path, files)
            self.assertIn(path, files["/cases/"])
            self.assertIn(path, files["/sitemap.xml"])
            if c.get("area"):
                self.assertIn(path, files[f'/areas/{c["area"]}/'])

    def test_case_links_hidden_when_no_cases(self):
        files, _ = build.render(self.site, self.regions, [], now=NOW)
        self.assertNotIn("/cases/", files)
        self.assertNotIn('href="/cases/"', files["/"])

    def test_no_price_table(self):
        files, _ = self.render()
        self.assertNotIn('class="price"', files["/services/toilet/"])

    def test_rss_never_empty(self):
        files, _ = build.render(self.site, [{**r} for r in self.regions], [], now=NOW)
        self.assertEqual(files["/rss.xml"].count("<item>"), len(self.site["services"]))

    def area_fixture(self):
        names = ["한빛", "푸른숲", "가람마을", "청솔", "은하수", "새솔", "다온", "미르", "누리", "솔빛"]
        cx = [{"code": f"A{i}", "name": f"{n}아파트", "dong": "가동"} for i, n in enumerate(names)]
        cx += [{"code": f"B{i}", "name": n, "dong": "나동"} for i, n in enumerate(["동백", "목련"])]
        return [{"slug": "test-gu", "code": "00000", "sido": "서울특별시", "name": "시험구", "short": "시험구",
                 "fetched": "2026-12-15", "complexes": cx}]

    def test_area_pages_from_public_data(self):
        files, report = build.render(self.site, self.regions, [], now=NOW, areas=self.area_fixture())
        self.assertIn("/areas/", files)
        self.assertIn("/areas/test-gu/", files)
        self.assertIn("/areas/test-gu/ga-dong/", files)           # 단지 10개 → 페이지
        self.assertNotIn("/areas/test-gu/na-dong/", files)        # 단지 2개 → 제외
        self.assertIn("한빛아파트", files["/areas/test-gu/ga-dong/"])
        self.assertIn("/areas/test-gu/ga-dong/", files["/sitemap.xml"])
        self.assertEqual(report.areas.skipped_small, 1)

    def test_romanized_slugs(self):
        import roman
        self.assertEqual(roman.slugify("신림동"), "sillim-dong")
        self.assertEqual(roman.slugify("종로구"), "jongno-gu")
        self.assertEqual(roman.slugify("문래동3가"), "mullae-dong-3-ga")

    def test_case_linked_to_area_dong_page(self):
        areas = self.area_fixture()
        case = {"slug": "2026-12-14-na-toilet", "area": "test-gu/na-dong", "service": "toilet", "date": "2026-12-14",
                "title": "시험구 나동 변기 교체", "summary": "요약", "problem": "누수", "work": "교체",
                "photos": ["work_sulbi/19.jpg"]}
        build.validate(self.site, self.regions, [case])
        files, _ = build.render(self.site, self.regions, [case], now=NOW, areas=areas)
        # 단지 2개라 원래는 페이지가 없는 동이지만, 실제 사례가 있으면 페이지가 생기고 사례가 연결됩니다
        self.assertIn("/areas/test-gu/na-dong/", files)
        self.assertIn("/cases/2026-12-14-na-toilet/", files["/areas/test-gu/na-dong/"])
        self.assertIn('href="/areas/test-gu/na-dong/"', files["/cases/2026-12-14-na-toilet/"])

if __name__ == "__main__":
    unittest.main()
