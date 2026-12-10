import argparse
import ast
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import random
import shutil
import subprocess
import tempfile
import unittest
from urllib.parse import quote, unquote, urlsplit
import xml.etree.ElementTree as ET

import godtoilet


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.text = []
        self.hidden = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))
        if tag in ("script", "style"):
            self.hidden = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = False

    def handle_data(self, value):
        if not self.hidden:
            self.text.append(value)


def normalize(value):
    return re.sub(r"\s+", "", value)


def legacy_descriptions():
    # Parse only; importing the old scripts would trigger file reads and other side effects.
    result = set()
    for name in ("baroddul.py", "housecares.py"):
        tree = ast.parse((godtoilet.ROOT / name).read_text(encoding="utf-8-sig"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "service_descriptions" for t in node.targets):
                result.update(text for values in ast.literal_eval(node.value).values() for text in values)
    return result


class GodtoiletTest(unittest.TestCase):
    def test_subdomain_validation_and_pagination_targets(self):
        self.assertEqual(godtoilet.validate_subdomain("Bungie"), "bungie")
        for value in ("", "a.b", "-bungie", "bungie-", "https://bungie", "a b", "a" * 64):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                godtoilet.validate_subdomain(value)
        routes = [(f"/areas/지역{i}/toilet-clog/", f"지역{i}") for i in range(12)]
        choices = iter(["bungie", "second"] * 6)
        links = godtoilet.pagination_links("godtoilet.com", ["bungie", "second"], chooser=lambda options: next(choices), routes=routes, current_path=routes[5][0])
        self.assertLessEqual(len(links), 9)
        self.assertEqual({urlsplit(link["url"]).hostname for link in links}, {"bungie.godtoilet.com", "second.godtoilet.com"})
        self.assertEqual(sum(link["current"] for link in links), 1)
        self.assertEqual({link["number"] for link in links}, {1, 3, 4, 5, 6, 7, 8, 9, 12})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            regions = root / "dong.txt"
            regions.write_text("서울특별시 은평구", encoding="utf-8")
            godtoilet.prepare_source(root, "godtoilet.com", regions, ["bungie", "second"])
            self.assertEqual(json.loads((root / "hugo.json").read_text(encoding="utf-8"))["baseURL"], "https://bungie.godtoilet.com/")
            pages = [p for p in (root / "content").rglob("*.md") if p.name != "_index.md"]
            self.assertEqual(len(pages), 4)
            for page in pages:
                data = json.loads(page.read_text(encoding="utf-8"))
                for link in data["pagination"]:
                    self.assertIn(urlsplit(link["url"]).hostname, ("bungie.godtoilet.com", "second.godtoilet.com"))

    def test_domains_reject_paths_and_shell_characters(self):
        self.assertEqual(godtoilet.validate_domain("GodToilet.com"), "godtoilet.com")
        for value in ("https://godtoilet.com", "godtoilet.com/path", "a.com & echo", "../", "-a.com"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                godtoilet.validate_domain(value)

    def test_regions_and_category_content(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dong.txt"
            with self.assertRaises(ValueError):
                godtoilet.read_regions(path)
            path.write_text("서울특별시\n서울특별시 은평구\n서울특별시  은평구\n\n서울특별시 은평구 수색동\n", encoding="utf-8")
            self.assertEqual(len(godtoilet.read_regions(path)), 3)
            for invalid in ("", "../../outside"):
                path.write_text(invalid, encoding="utf-8")
                with self.assertRaises(ValueError):
                    godtoilet.read_regions(path)
        self.assertEqual([s["category"] for s in godtoilet.SERVICES], ["변기", "세면대", "수전", "하수구"])
        for service in godtoilet.SERVICES:
            pages = [godtoilet.category_page("서울특별시 은평구", service, random.Random(seed)) for seed in range(20)]
            self.assertGreater(len({p["title"] for p in pages}), 1)
            self.assertGreater(len({p["intro"] for p in pages}), 1)
            self.assertGreater(len({p["prepare"] for p in pages}), 1)
            self.assertGreater(len({p["cost"] for p in pages}), 1)
            self.assertEqual(len({p["url"] for p in pages}), 1)
            for page in pages:
                self.assertIn("서울특별시 은평구", page["title"])
                self.assertIn(service["category"], page["title"])
                self.assertEqual(page["steps"], service["steps"])
                self.assertEqual({f["q"] for f in page["faq"]}, {f["q"] for f in service["faq"]})

    def test_keyword_title_quota_and_category_pools(self):
        for count in (1, 3, 20, 472, 797):
            selected = godtoilet.keyword_region_indexes(count, random.Random(42))
            self.assertEqual(len(selected), (count * godtoilet.TITLE_KEYWORD_PERCENT + 99) // 100)
            self.assertTrue(selected <= set(range(count)))
        for service in godtoilet.SERVICES:
            for title in godtoilet.KEYWORD_TITLES[service["slug"]]:
                self.assertIn("업체", title)
                self.assertIn(godtoilet.KEYWORD_TERMS[service["slug"]], title)
                self.assertIn(service["category"], title)
            for enabled in (True, False):
                page = godtoilet.category_page("서울특별시 은평구", service, random.Random(42), use_keywords=enabled)
                self.assertEqual("업체" in page["headline"] and godtoilet.KEYWORD_TERMS[service["slug"]] in page["headline"], enabled)
                self.assertEqual(page["title"], page["headline"] + " | " + godtoilet.BRAND)

    def test_rss_caps_items_and_preserves_unicode_and_xml_characters(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "index.xml"
            pages = [{"url": f"/areas/서울특별시/{i}/", "title": f"변기 막힘 & 업체 <상담> {i}",
                      "description": "지역 상담 & 작업 안내", "category": "변기"} for i in range(1888)]
            godtoilet.write_rss(path, "bungie.godtoilet.com", pages)
            items = ET.parse(path).findall("channel/item")
            self.assertEqual(len(items), godtoilet.RSS_ITEM_LIMIT)
            self.assertLess(path.stat().st_size, 100_000)
            self.assertEqual(items[0].findtext("title"), pages[0]["title"])
            self.assertEqual(items[-1].findtext("description"), pages[49]["description"])
            self.assertEqual(len({item.findtext("link") for item in items}), len(items))

    @unittest.skipUnless(shutil.which("hugo"), "Hugo is required for integration validation")
    def test_build_links_metadata_and_determinism(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            regions = root / "dong.txt"
            regions.write_text("서울특별시\n서울특별시 종로구\n서울특별시 은평구 수색동\n", encoding="utf-8")
            godtoilet.prepare_source(root, "godtoilet.com", regions)
            command = [shutil.which("hugo"), "--source", str(root), "--minify", "--panicOnWarning"]
            subprocess.run(command, check=True, capture_output=True)
            output = root / "public"
            snapshots = {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()}
            home = output / "index.html"
            pages = [p for p in output.rglob("index.html") if p != home]
            expected_regions = godtoilet.read_regions(regions)
            expected_count = len(expected_regions) * 4
            self.assertEqual(expected_count, 12)
            # A real home page replaces the old root redirect.
            self.assertFalse((output / "_redirects").exists())
            self.assertEqual(len(list((root / "content").rglob("*.md"))), 13)
            home_doc = Document(home.read_text(encoding="utf-8"))
            self.assertTrue(next(a for tag, a in home_doc.elements if tag == "link" and a.get("rel") == "canonical")["href"] == "https://bungie.godtoilet.com/")
            home_links = {unquote(a["href"]) for tag, a in home_doc.elements if tag == "a" and a.get("href", "").startswith("/areas/")}
            self.assertEqual(len(home_links), expected_count)
            for link in home_links:
                self.assertTrue((output / link.lstrip("/") / "index.html").is_file(), link)
            self.assertTrue((output / "favicon.svg").is_file())
            self.assertEqual(len(pages), expected_count)
            canonicals = set()
            descriptions = set()
            legacy = legacy_descriptions()
            self.assertTrue(legacy, "Legacy source must be available for the comparison")
            for page in pages:
                html = page.read_text(encoding="utf-8")
                doc = Document(html)
                with self.subTest(page=page.relative_to(output)):
                    visible = normalize(" ".join(doc.text))
                    for sentence in legacy:
                        if len(normalize(sentence)) >= 25:
                            self.assertNotIn(normalize(sentence), visible, "Copied legacy service description")
                    self.assertIn("변기신", visible)
                    for old_brand in ("갓토일렛", "바로뚫음", "홈케어"):
                        self.assertNotIn(old_brand, visible)
                    photos = [a["src"] for tag, a in doc.elements if tag == "img" and a.get("src", "").startswith("/images/work/")]
                    self.assertEqual(len(photos), godtoilet.WORK_IMAGE_COUNT)
                    self.assertEqual(len(photos), len(set(photos)))
                    hero = [a for tag, a in doc.elements if tag == "img" and a.get("src") == godtoilet.HERO_IMAGE]
                    self.assertEqual(len(hero), 1)
                    for asset in [godtoilet.HERO_IMAGE, *photos]:
                        relative = asset.lstrip("/")
                        self.assertEqual((output / relative).read_bytes(), (godtoilet.ROOT / "static" / relative).read_bytes())
                    og_brand = [a["content"] for tag, a in doc.elements if tag == "meta" and a.get("property") == "og:site_name"]
                    self.assertEqual(og_brand, ["변기신"])
                    og_image = [a["content"] for tag, a in doc.elements if tag == "meta" and a.get("property") == "og:image"]
                    self.assertEqual(og_image, ["https://bungie.godtoilet.com" + photos[0]])
                    description = [a["content"] for tag, a in doc.elements if tag == "meta" and a.get("name") == "description"]
                    self.assertEqual(len(description), 1)
                    descriptions.update(description)
                    self.assertEqual(sum(tag == "h1" for tag, _ in doc.elements), 1)
                    self.assertEqual(sum(tag == "main" for tag, _ in doc.elements), 1)
                    canonical = [a["href"] for tag, a in doc.elements if tag == "link" and a.get("rel") == "canonical"]
                    route = page.relative_to(output).as_posix().removesuffix("index.html")
                    self.assertEqual(canonical, ["https://bungie.godtoilet.com/" + quote(route, safe="/")])
                    canonicals.update(canonical)
                    forms = [a for tag, a in doc.elements if tag == "form"]
                    self.assertEqual(forms[0]["action"], godtoilet.FORM)
                    self.assertEqual(forms[0]["method"].lower(), "post")
                    for field in ("sido", "sigungu"):
                        selects = [a for tag, a in doc.elements if tag == "select" and a.get("name") == field]
                        self.assertEqual(len(selects), 1)
                        self.assertIn("required", selects[0])
                    checkboxes = [a for tag, a in doc.elements if tag == "input" and a.get("type") == "checkbox"]
                    self.assertIn("required", checkboxes[0])
                    self.assertNotIn("checked", checkboxes[0])
                    ids = [a["id"] for _, a in doc.elements if "id" in a]
                    self.assertEqual(len(ids), len(set(ids)))
                    for tag, attrs in doc.elements:
                        target = attrs.get("href" if tag == "a" else "src" if tag == "img" else "", "")
                        if target.startswith("/"):
                            parsed = urlsplit(target)
                            path = output / unquote(parsed.path).lstrip("/")
                            self.assertTrue(path.is_file() or (path / "index.html").is_file(), target)
                            if parsed.fragment:
                                linked = path if path.is_file() else path / "index.html"
                                linked_doc = Document(linked.read_text(encoding="utf-8"))
                                self.assertIn(parsed.fragment, [a.get("id") for _, a in linked_doc.elements], target)
                        elif target.startswith("https://") and tag == "a":
                            if target != godtoilet.KAKAO:
                                parsed = urlsplit(target)
                                self.assertEqual(parsed.hostname, "bungie.godtoilet.com")
                                self.assertTrue((output / unquote(parsed.path).lstrip("/") / "index.html").is_file(), target)
                    numbered = [a for tag, a in doc.elements if tag == "a" and "번: " in a.get("aria-label", "")]
                    self.assertGreater(len(numbered), 0)
                    self.assertLessEqual(len(numbered), 9)
                    self.assertEqual(sum(a.get("aria-current") == "page" for a in numbered), 1)
                    self.assertEqual(unquote(next(a["href"] for a in numbered if a.get("aria-current") == "page")), unquote(canonical[0]))
                    region_field = [a["value"] for tag, a in doc.elements if tag == "input" and a.get("name") == "region"]
                    if region_field:
                        self.assertIn(region_field[0], expected_regions)
                        category = next(s for s in godtoilet.SERVICES if page.parent.name == s["slug"])
                        self.assertIn(normalize(region_field[0]), visible)
                        self.assertIn(category["category"], visible)
                        self.assertIn(category["name"], [a["value"] for tag, a in doc.elements if tag == "option" and "selected" in a])
                        parts = region_field[0].split(maxsplit=2)
                        selected = [a["value"] for tag, a in doc.elements if tag == "option" and "selected" in a]
                        self.assertIn(parts[0], selected)
                        if len(parts) > 1:
                            self.assertIn(parts[1], selected)
                        self.assertEqual([a.get("value") or "" for tag, a in doc.elements if tag == "input" and a.get("name") == "detail-address"], [parts[2] if len(parts) > 2 else ""])
                        self.assertIn(region_field[0], description[0])
            sitemap = ET.parse(output / "sitemap.xml")
            urls = {node.text for node in sitemap.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")}
            self.assertEqual(urls, canonicals | {"https://bungie.godtoilet.com/"})
            self.assertTrue(all(node.text for node in sitemap.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}lastmod")))
            feed = ET.parse(output / "index.xml").getroot()
            self.assertEqual(feed.tag, "rss")
            self.assertEqual(feed.get("version"), "2.0")
            items = feed.findall("channel/item")
            self.assertEqual(len(items), expected_count)
            self.assertEqual({item.findtext("link") for item in items}, canonicals)
            self.assertEqual(feed.find("channel/{http://www.w3.org/2005/Atom}link").get("href"), "https://bungie.godtoilet.com/index.xml")
            for item in items:
                self.assertEqual(item.findtext("guid"), item.findtext("link"))
                target = output / unquote(urlsplit(item.findtext("link")).path).lstrip("/") / "index.html"
                html = target.read_text(encoding="utf-8")
                self.assertIn(item.findtext("title"), html)
                self.assertIn("Q. ", item.findtext("description"))
            self.assertIn("https://bungie.godtoilet.com/sitemap.xml", (output / "robots.txt").read_text(encoding="utf-8"))
            self.assertEqual(len(descriptions), expected_count)
            subprocess.run(command, check=True, capture_output=True)
            self.assertEqual(snapshots, {p.relative_to(output): p.read_bytes() for p in output.rglob("*") if p.is_file()})


if __name__ == "__main__":
    unittest.main()
