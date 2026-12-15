"""변기·수전·세면대 교체 지역 사이트 생성기.

    python sulbi_site/build.py              # 빌드 + 품질 리포트 (public_sulbi/)
    python sulbi_site/build.py --serve      # 빌드 후 http://127.0.0.1:1313 미리보기
    python sulbi_site/build.py --deploy     # 빌드 → Cloudflare Pages 배포 → 실제 주소 확인

스팸 회피 원칙과 데이터 작성법은 sulbi_site/README.md 참고.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
STATIC = HERE / "static"
IMAGES = HERE.parent / "static" / "images"   # 기존 프로젝트의 사진 폴더를 그대로 사용
OUTPUT = HERE.parent / "public_sulbi"
MARKER = ".sulbi-generated"
KST = timezone(timedelta(hours=9))

# ── 품질 기준: 이 기준을 못 넘는 지역은 페이지를 만들지 않는다 ──
MIN_INTRO = 150          # 지역 소개글 최소 글자 수 (공백 제외 아님, 그대로)
MIN_LOCAL_NOTES = 2      # 그 지역에서만 쓸 수 있는 현장 메모 최소 개수
MIN_CASES = 1            # 그 지역 실제 시공 사례 최소 개수
MAX_SIMILARITY = 0.30    # 지역 페이지끼리 본문 3-gram 겹침 비율 상한
RSS_LIMIT = 30

SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
NAVER_RE = re.compile(r"naver[0-9a-f]{32}\.html")
PLACEHOLDER_PHONE = "010-0000-0000"

e = html.escape


# ───────────────────────── 데이터 ─────────────────────────

def load_data(data_dir: Path = DATA) -> tuple[dict, list[dict], list[dict]]:
    read = lambda name: json.loads((data_dir / name).read_text(encoding="utf-8"))
    site, regions, cases = read("site.json"), read("regions.json"), read("cases.json")
    validate(site, regions, cases)
    return site, regions, cases


def validate(site: dict, regions: list[dict], cases: list[dict], images: Path = IMAGES) -> None:
    errors: list[str] = []
    services = {s["slug"] for s in site["services"]}
    region_slugs: set[str] = set()
    for r in regions:
        slug = r.get("slug", "")
        if not SLUG_RE.fullmatch(slug):
            errors.append(f"지역 slug는 영문 소문자·숫자·하이픈만: {slug!r}")
        if slug in region_slugs:
            errors.append(f"지역 slug 중복: {slug}")
        region_slugs.add(slug)
        for key in ("group", "name", "full_name"):
            if not r.get(key):
                errors.append(f"{slug}: {key} 누락")
    for r in regions:
        for n in r.get("neighbors", []):
            if n not in region_slugs:
                errors.append(f"{r['slug']}: 없는 인근 지역 {n}")
    case_slugs: set[str] = set()
    for c in cases:
        slug = c.get("slug", "")
        if not SLUG_RE.fullmatch(slug):
            errors.append(f"사례 slug 형식 오류: {slug!r}")
        if slug in case_slugs:
            errors.append(f"사례 slug 중복: {slug}")
        case_slugs.add(slug)
        if c.get("area"):
            if not re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", c["area"]):
                errors.append(f"{slug}: area 는 '시군구slug/동slug' 형식 (예: paju/dongpae-dong)")
        elif c.get("region") not in region_slugs:
            errors.append(f"{slug}: 없는 지역 {c.get('region')}")
        if c.get("service") not in services:
            errors.append(f"{slug}: 없는 서비스 {c.get('service')}")
        try:
            date.fromisoformat(c.get("date", ""))
        except ValueError:
            errors.append(f"{slug}: 날짜는 YYYY-MM-DD")
        for key in ("title", "summary", "problem", "work"):
            if not c.get(key, "").strip():
                errors.append(f"{slug}: {key} 누락")
        if not c.get("photos"):
            errors.append(f"{slug}: 사진이 최소 1장 필요")
    for path in used_images(site, cases):
        if not (images / path).is_file():
            errors.append(f"사진 파일 없음: static/images/{path}")
    for name in site.get("naver_verification", []):
        if not NAVER_RE.fullmatch(name):
            errors.append(f"네이버 인증 파일명 형식 오류: {name}")
    if errors:
        raise ValueError("데이터 오류:\n - " + "\n - ".join(errors))


def used_images(site: dict, cases: list[dict]) -> list[str]:
    paths = [h["src"] for h in site.get("hero_images", [])]
    for s in site["services"]:
        paths += [s["hero"], *s.get("gallery", [])]
    for c in cases:
        paths += c.get("photos", [])
    return list(dict.fromkeys(paths))


def region_problems(region: dict, region_cases: list[dict]) -> list[str]:
    """비어 있으면 페이지 생성 가능. 아니면 무엇을 채워야 하는지 반환."""
    problems = []
    if len(region.get("intro", "").strip()) < MIN_INTRO:
        problems.append(f"소개글 {MIN_INTRO}자 이상")
    if len([n for n in region.get("local_notes", []) if n.strip()]) < MIN_LOCAL_NOTES:
        problems.append(f"현장 메모 {MIN_LOCAL_NOTES}개 이상")
    if len(region_cases) < MIN_CASES:
        problems.append("실제 시공 사례")
    travel = region.get("travel") or {}
    if not all(travel.get(k) for k in ("time", "fee", "hours")):
        problems.append("출장 정보(time·fee·hours)")
    return problems


def deploy_blockers(site: dict, regions: list[dict], cases: list[dict]) -> list[str]:
    blockers = []
    if site["phone"] == PLACEHOLDER_PHONE:
        blockers.append("site.json phone 이 예시 번호입니다")
    if "YOUR-" in site["base_url"] or "YOUR-" in site["cf_project"]:
        blockers.append("site.json base_url / cf_project 를 실제 값으로 바꾸세요")
    blockers += [f"지역 '{r['full_name']}' 이 예시 문안입니다 (example)" for r in regions if r.get("example")]
    blockers += [f"사례 '{c['slug']}' 가 예시입니다 (example)" for c in cases if c.get("example")]
    return blockers


# ───────────────────────── 유사도 ─────────────────────────

def text_of(markup: str) -> str:
    markup = re.sub(r"<(script|style)\b.*?</\1>", " ", markup, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = re.findall(r"[0-9A-Za-z가-힣]+", text)
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def similarity(a: str, b: str) -> float:
    sa, sb = shingles(a), shingles(b)
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


# ───────────────────────── HTML 조각 ─────────────────────────

ICONS = {
    "toilet": '<path d="M6 3h8v6H6z"/><path d="M4 9h16v1a7 7 0 0 1-7 7h-2a7 7 0 0 1-7-7z"/><path d="M8 17l-1 4h10l-1-4"/>',
    "faucet": '<path d="M4 10h8a4 4 0 0 1 4 4v1"/><path d="M8 6h4"/><path d="M10 6v4"/><path d="M16 18v.5M16 21v.5"/><path d="M4 8v5"/>',
    "basin": '<path d="M3 10h18a9 9 0 0 1-18 0z"/><path d="M12 4v3"/><path d="M10 4h4"/><path d="M12 19v2"/>',
    "phone": '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
    "chat": '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1.1-4.6A8 8 0 1 1 21 12z"/>',
    "pin": '<path d="M12 21s-7-6.2-7-12a7 7 0 0 1 14 0c0 5.8-7 12-7 12z"/><circle cx="12" cy="9" r="2.5"/>',
    "check": '<path d="M5 12l5 5L20 7"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "camera": '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
}


def icon(name: str, cls: str = "ico") -> str:
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def paragraphs(text: str) -> str:
    return "".join(f"<p>{e(p.strip())}</p>" for p in re.split(r"\n\s*\n", text) if p.strip())


def img(path: str, alt: str, cls: str = "", eager: bool = False) -> str:
    loading = "eager" if eager else "lazy"
    cls_attr = f' class="{cls}"' if cls else ""
    return f'<img src="/images/{e(path)}" alt="{e(alt)}" loading="{loading}" decoding="async"{cls_attr}>'


def jsonld(data: dict) -> str:
    raw = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{raw}</script>'


def breadcrumb(site: dict, items: list[tuple[str, str | None]]) -> str:
    links = []
    for name, href in items:
        links.append(f'<a href="{href}">{e(name)}</a>' if href else f'<span aria-current="page">{e(name)}</span>')
    data = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": name, **({"item": site["base_url"] + href} if href else {})}
        for i, (name, href) in enumerate(items, 1)]}
    return f'<nav class="crumbs" aria-label="현재 위치">{" <span>›</span> ".join(links)}</nav>' + jsonld(data)


def cta_buttons(site: dict, light: bool = False) -> str:
    out = f'<a class="btn btn-call{" btn-light" if light else ""}" href="tel:{e(site["phone"])}">{icon("phone")}{e(site["phone"])}</a>'
    if site.get("kakao"):
        out += f'<a class="btn btn-kakao" href="{e(site["kakao"])}" rel="nofollow noopener" target="_blank">{icon("chat")}카톡으로 사진 보내기</a>'
    return f'<div class="cta-row">{out}</div>'


def case_card(c: dict, regions: dict, services: dict) -> str:
    s = services[c["service"]]
    place = c.get("_place") or f'{regions[c["region"]]["group"]} {regions[c["region"]]["name"]}'
    return (f'<a class="case-card" href="/cases/{c["slug"]}/">'
            f'<div class="case-thumb">{img(c["photos"][0], c["title"])}<span class="chip chip-on-img">{e(s["name"])}</span></div>'
            f'<div class="case-body"><div class="case-meta">{icon("pin", "ico-sm")}{e(place)} · {e(c["date"])}</div>'
            f'<h3>{e(c["title"])}</h3><p>{e(c["summary"])}</p></div></a>')


def service_card(s: dict) -> str:
    return (f'<a class="svc-card" href="/services/{s["slug"]}/">'
            f'<div class="svc-img">{img(s["hero"], s["name"] + " 작업 사진")}</div>'
            f'<div class="svc-body"><div class="svc-ico">{icon(s["icon"])}</div><h3>{e(s["name"])}</h3>'
            f'<p>{e(s["short"])}</p><span class="more">작업 과정 보기 →</span></div></a>')


def area_chips(regions: list[dict], ready: set[str], current: str | None = None) -> str:
    groups: dict[str, list[dict]] = {}
    for r in regions:
        groups.setdefault(r["group"], []).append(r)
    out = []
    for group, items in groups.items():
        chips = []
        for r in items:
            if r["slug"] == current:
                chips.append(f'<span class="area area-current">{e(r["name"])}</span>')
            elif r["slug"] in ready:
                chips.append(f'<a class="area area-link" href="/areas/{r["slug"]}/">{e(r["name"])}</a>')
            else:
                chips.append(f'<span class="area">{e(r["name"])}</span>')
        out.append(f'<div class="area-group"><h3>{e(group)}</h3><div class="area-list">{"".join(chips)}</div></div>')
    return f'<div class="areas">{"".join(out)}</div>'


def area_block(site: dict, regions: list[dict], ready: set[str]) -> str:
    if site.get("_areas"):
        import area_pages
        return area_pages.area_nav(sys.modules[__name__], site["_areas"])
    return area_chips(regions, ready)


# ───────────────────────── 페이지 ─────────────────────────

@dataclass
class Page:
    path: str
    title: str
    description: str
    body: str
    og_image: str | None = None
    og_type: str = "website"
    noindex: bool = False
    lastmod: str | None = None
    in_sitemap: bool = True
    head_extra: str = ""


def shell(site: dict, page: Page) -> str:
    base = site["base_url"]
    url = base + page.path
    og_img = f'<meta property="og:image" content="{e(base)}/images/{e(page.og_image)}">' if page.og_image else ""
    nav = "".join(f'<a href="/services/{s["slug"]}/">{e(s["name"])}</a>' for s in site["services"])
    has_cases = site.get("_has_cases", False)
    case_nav = '<a href="/cases/">시공 사례</a>' if has_cases else ""
    rss_link = f'<link rel="alternate" type="application/rss+xml" title="{e(site["brand"])}" href="{e(base)}/rss.xml">'
    kakao = (f'<a class="bar-kakao" href="{e(site["kakao"])}" rel="nofollow noopener" target="_blank">{icon("chat")}카톡 상담</a>'
             if site.get("kakao") else "")
    biz = site.get("business", {})
    biz_line = " · ".join(e(v) for v in (biz.get("owner") and f"대표 {biz['owner']}", biz.get("registration") and f"사업자등록번호 {biz['registration']}", biz.get("address")) if v)
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(page.title)}</title>
<meta name="description" content="{e(page.description)}">
<link rel="canonical" href="{e(url)}">
{'<meta name="robots" content="noindex, follow">' if page.noindex else ''}
{f'<meta name="naver-site-verification" content="{e(site["naver_meta"])}">' if site.get("naver_meta") else ''}
<meta property="og:type" content="{page.og_type}">
<meta property="og:site_name" content="{e(site["brand"])}">
<meta property="og:title" content="{e(page.title)}">
<meta property="og:description" content="{e(page.description)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:locale" content="ko_KR">
{og_img}
{rss_link}
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/style.css">
{page.head_extra}
</head>
<body>
<header class="top">
  <div class="wrap top-inner">
    <a class="logo" href="/"><span class="logo-mark">{icon("faucet")}</span><span><b>{e(site["brand"])}</b><small>{e(site["tagline"])}</small></span></a>
    <nav class="menu">{nav}{case_nav}<a href="{'/areas/' if site.get('_areas') else '/#areas'}">출장 지역</a></nav>
    <a class="top-call" href="tel:{e(site["phone"])}">{icon("phone")}<span>{e(site["phone"])}</span></a>
  </div>
</header>
<main>
{page.body}
</main>
<footer class="foot">
  <div class="wrap foot-inner">
    <div><b>{e(site["brand"])}</b><p>{e(site["tagline"])} · 전화 {e(site["phone"])}</p>{f"<p>{biz_line}</p>" if biz_line else ""}</div>
    <nav>{nav}{case_nav}<a href="/sitemap.xml">사이트맵</a><a href="/rss.xml">RSS</a></nav>
  </div>
</footer>
<div class="bar"><a class="bar-call" href="tel:{e(site["phone"])}">{icon("phone")}전화 상담</a>{kakao}</div>
</body>
</html>
"""


def home_page(site, regions, ready, cases, region_by, service_by) -> Page:
    heroes = site["hero_images"]
    trust = [("camera", "사진으로 먼저 확인", "방문 전에 사진을 보고 맞는 제품과 예상 비용을 안내합니다."),
             ("check", "제품값·작업비 따로", "무엇에 얼마가 드는지 나눠서 미리 말씀드립니다."),
             ("clock", "누수 확인 후 마무리", "물을 여러 번 틀고 내려 보며 새는 곳이 없는지 함께 봅니다.")]
    steps = ["사진 보내기", "제품·비용 안내", "방문 작업", "누수 확인·정리"]
    recent = "".join(case_card(c, region_by, service_by) for c in cases[:6])
    body = f"""
<section class="hero">
  <div class="wrap hero-inner">
    <div class="hero-text">
      <span class="eyebrow">{e(site["tagline"])}</span>
      <h1>{e(site["brand"])}<br><em>변기·수전·세면대</em> 교체</h1>
      <p class="lead">{e(site["about"])}</p>
      {cta_buttons(site)}
    </div>
    <div class="hero-photos">
      {"".join(img(h["src"], h["alt"], f"hp hp-{i}", eager=True) for i, h in enumerate(heroes))}
    </div>
  </div>
</section>
<section class="trust"><div class="wrap trust-grid">
  {"".join(f'<div class="trust-item">{icon(i)}<div><b>{e(t)}</b><p>{e(d)}</p></div></div>' for i, t, d in trust)}
</div></section>
<section class="sec"><div class="wrap">
  <div class="sec-head"><h2>교체 서비스</h2><p>세 가지 작업만 합니다. 그래서 자주 하고, 잘 압니다.</p></div>
  <div class="svc-grid">{"".join(service_card(s) for s in site["services"])}</div>
</div></section>
<section class="sec sec-tint"><div class="wrap">
  <div class="sec-head"><h2>진행 순서</h2></div>
  <ol class="flow">{"".join(f'<li><span>{i}</span>{e(s)}</li>' for i, s in enumerate(steps, 1))}</ol>
</div></section>
{f'<section class="sec"><div class="wrap"><div class="sec-head"><h2>최근 시공 사례</h2><a class="link" href="/cases/">전체 보기 →</a></div><div class="case-grid">{recent}</div></div></section>' if recent else ''}
<section class="sec sec-tint" id="areas"><div class="wrap">
  <div class="sec-head"><h2>출장 지역</h2><p>{"지역을 누르면 동별 아파트 단지 정보를 볼 수 있습니다." if site.get("_areas") else "밑줄이 있는 지역은 그 지역 시공 사례와 출장 정보를 따로 정리해 두었습니다." if ready else "아래 지역으로 출장합니다. 다른 지역도 전화로 문의해 주세요."}</p></div>
  {area_block(site, regions, ready)}
</div></section>
<section class="band"><div class="wrap band-inner"><div><h2>사진 한 장이면 견적이 빨라요</h2><p>변기·수전·세면대 전체가 보이게 찍어 보내 주세요.</p></div>{cta_buttons(site, light=True)}</div></section>
"""
    ld = {"@context": "https://schema.org", "@type": "Plumber", "name": site["brand"], "url": site["base_url"] + "/",
          "telephone": site["phone"], "description": site["about"],
          "image": f'{site["base_url"]}/images/{heroes[0]["src"]}',
          "areaServed": [r["full_name"] for r in regions],
          "makesOffer": [{"@type": "Offer", "itemOffered": {"@type": "Service", "name": s["name"]}} for s in site["services"]]}
    if site.get("business", {}).get("address"):
        ld["address"] = site["business"]["address"]
    return Page("/", f'{site["brand"]} | 변기·수전·세면대 교체',
                f'{site["brand"]}: 변기 교체, 수전 교체, 세면대 교체. 사진으로 먼저 확인하고 제품값과 작업비를 나눠 안내합니다.',
                body + jsonld(ld), og_image=heroes[0]["src"])


def service_page(site, s, regions, ready, cases, region_by, service_by) -> Page:
    s_cases = [c for c in cases if c["service"] == s["slug"]]
    gallery = "".join(f'<figure>{img(p, s["name"] + " 작업 사진")}</figure>' for p in s.get("gallery", []))
    faq = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in s["faq"])
    case_html = "".join(case_card(c, region_by, service_by) for c in s_cases[:6])
    others = "".join(f'<a class="mini-svc" href="/services/{o["slug"]}/">{icon(o["icon"])}{e(o["name"])}</a>'
                     for o in site["services"] if o["slug"] != s["slug"])
    body = f"""
<section class="page-hero"><div class="wrap split">
  <div>
    {breadcrumb(site, [("홈", "/"), (s["name"], None)])}
    <h1>{e(s["name"])}</h1>
    <p class="lead">{e(s["summary"])}</p>
    <ul class="facts"><li>{icon("clock")}작업 시간 <b>{e(s["time"])}</b></li></ul>
    {cta_buttons(site)}
  </div>
  <div class="split-img">{img(s["hero"], s["name"] + " 작업 사진", eager=True)}</div>
</div></section>
<section class="sec"><div class="wrap">
  <h2>이럴 때 교체를 권해요</h2>
  <ul class="signs">{"".join(f"<li>{icon('check')}<span>{e(x)}</span></li>" for x in s["signs"])}</ul>
</div></section>
<section class="sec sec-tint"><div class="wrap">
  <h2>작업 과정</h2>
  <ol class="steps">{"".join(f"<li><span>{i}</span><p>{e(x)}</p></li>" for i, x in enumerate(s["steps"], 1))}</ol>
</div></section>
{f'<section class="sec"><div class="wrap"><h2>작업 사진</h2><div class="gallery">{gallery}</div></div></section>' if gallery else ''}
<section class="sec sec-tint"><div class="wrap narrow">
  <h2>견적 안내</h2>
  <p>{e(s["price_note"])}</p>
</div></section>
<section class="sec"><div class="wrap narrow"><h2>자주 묻는 질문</h2><div class="faq">{faq}</div></div></section>
{f'<section class="sec sec-tint"><div class="wrap"><h2>{e(s["name"])} 시공 사례</h2><div class="case-grid">{case_html}</div></div></section>' if case_html else ''}
<section class="sec"><div class="wrap">
  <h2>출장 지역</h2>{area_block(site, regions, ready)}
  <div class="other-svc"><span>다른 서비스</span>{others}</div>
</div></section>
"""
    ld = [{"@context": "https://schema.org", "@type": "Service", "name": s["name"], "serviceType": s["name"],
           "description": s["summary"], "provider": {"@type": "Plumber", "name": site["brand"], "telephone": site["phone"]},
           "areaServed": [r["full_name"] for r in regions]},
          {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
              {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in s["faq"]]}]
    return Page(f'/services/{s["slug"]}/', f'{s["name"]} 작업 과정 안내 | {site["brand"]}', s["summary"][:150],
                body + "".join(jsonld(x) for x in ld), og_image=s["hero"])


def region_page(site, r, r_cases, regions, ready, region_by, service_by) -> tuple[Page, str]:
    t = r["travel"]
    name = f'{r["group"]} {r["name"]}' if r["group"] != r["name"] else r["name"]
    notes = "".join(f"<li>{icon('check')}<span>{e(n)}</span></li>" for n in r["local_notes"] if n.strip())
    case_html = "".join(case_card(c, region_by, service_by) for c in r_cases)
    neighbors = [region_by[n] for n in r.get("neighbors", [])]
    near = "".join(f'<a class="area area-link" href="/areas/{n["slug"]}/">{e(n["group"])} {e(n["name"])}</a>' if n["slug"] in ready
                   else f'<span class="area">{e(n["group"])} {e(n["name"])}</span>' for n in neighbors)
    svc = "".join(f'<a class="mini-svc" href="/services/{s["slug"]}/">{icon(s["icon"])}{e(s["name"])} 작업 과정</a>' for s in site["services"])
    main = f"""
<section class="page-hero"><div class="wrap narrow">
  {breadcrumb(site, [("홈", "/"), ("출장 지역", "/#areas"), (name, None)])}
  <h1>{e(name)} 변기·수전·세면대 교체</h1>
  <div class="lead">{paragraphs(r["intro"])}</div>
  <div class="info-cards">
    <div>{icon("clock")}<small>이동 시간</small><b>{e(t["time"])}</b></div>
    <div>{icon("pin")}<small>출장비</small><b>{e(t["fee"])}</b></div>
    <div>{icon("phone")}<small>방문 가능 시간</small><b>{e(t["hours"])}</b></div>
  </div>
  {cta_buttons(site)}
</div></section>
<section class="sec"><div class="wrap narrow">
  <h2>{e(r["name"])} 현장에서 자주 보는 상황</h2>
  <ul class="signs">{notes}</ul>
</div></section>
<section class="sec sec-tint"><div class="wrap">
  <h2>{e(r["name"])} 시공 사례</h2>
  <div class="case-grid">{case_html}</div>
</div></section>
<section class="sec"><div class="wrap narrow">
  <h2>서비스별 안내</h2><div class="other-svc">{svc}</div>
  {f'<h2 class="mt">가까운 출장 지역</h2><div class="area-list">{near}</div>' if near else ''}
</div></section>
"""
    ld = {"@context": "https://schema.org", "@type": "Service", "name": f'{r["full_name"]} 변기·수전·세면대 교체',
          "provider": {"@type": "Plumber", "name": site["brand"], "telephone": site["phone"]},
          "areaServed": {"@type": "Place", "name": r["full_name"]},
          "serviceType": [s["name"] for s in site["services"]]}
    desc = re.sub(r"\s+", " ", r["intro"]).strip()[:150]
    lastmod = max(c["date"] for c in r_cases)
    page = Page(f'/areas/{r["slug"]}/', f'{name} 변기·수전·세면대 교체 | {site["brand"]}', desc,
                main + jsonld(ld), og_image=r_cases[0]["photos"][0], lastmod=lastmod)
    return page, main


def case_page(site, c, region_by, service_by, ready) -> Page:
    s = service_by[c["service"]]
    region_name = c["_place"]
    region_link = f'<a href="{c["_place_href"]}">{e(region_name)}</a>' if c.get("_place_href") else e(region_name)
    photos = c["photos"]
    rows = [("현장", c.get("place")), ("상태", c["problem"]), ("작업 내용", c["work"]),
            ("사용 제품", c.get("product")), ("작업 시간", c.get("duration")), ("비용", c.get("cost"))]
    body = f"""
<section class="page-hero"><div class="wrap narrow">
  {breadcrumb(site, [("홈", "/"), ("시공 사례", "/cases/"), (c["title"], None)])}
  <div class="case-tags"><span class="chip">{e(s["name"])}</span><span class="chip chip-soft">{icon("pin", "ico-sm")}{region_link}</span><time datetime="{c["date"]}">{e(c["date"])}</time></div>
  <h1>{e(c["title"])}</h1>
  <p class="lead">{e(c["summary"])}</p>
</div></section>
<section class="sec"><div class="wrap narrow">
  <div class="case-photos">{"".join(f"<figure>{img(p, c['title'] + f' 사진 {i}', eager=i == 1)}</figure>" for i, p in enumerate(photos, 1))}</div>
  <dl class="case-detail">{"".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in rows if v)}</dl>
  <div class="other-svc"><a class="mini-svc" href="/services/{s["slug"]}/">{icon(s["icon"])}{e(s["name"])} 작업 과정 보기</a><a class="mini-svc" href="/cases/">다른 사례 보기</a></div>
  {cta_buttons(site)}
</div></section>
"""
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": c["title"], "datePublished": c["date"],
          "image": [f'{site["base_url"]}/images/{p}' for p in photos], "description": c["summary"],
          "author": {"@type": "Organization", "name": site["brand"]}}
    return Page(f'/cases/{c["slug"]}/', f'{c["title"]} | {site["brand"]}', c["summary"][:150],
                body + jsonld(ld), og_image=photos[0], og_type="article", lastmod=c["date"])


def cases_index(site, cases, region_by, service_by) -> Page:
    body = f"""
<section class="page-hero"><div class="wrap">
  {breadcrumb(site, [("홈", "/"), ("시공 사례", None)])}
  <h1>시공 사례</h1>
  <p class="lead">직접 작업한 변기·수전·세면대 교체 기록입니다. 현장 상태와 작업 내용, 사용한 제품을 그대로 적었습니다.</p>
</div></section>
<section class="sec"><div class="wrap"><div class="case-grid">{"".join(case_card(c, region_by, service_by) for c in cases)}</div></div></section>
"""
    return Page("/cases/", f'시공 사례 | {site["brand"]}', "변기·수전·세면대 교체 시공 사례 모음. 현장 상태, 작업 내용, 사용 제품을 정리했습니다.",
                body, og_image=cases[0]["photos"][0] if cases else None, lastmod=cases[0]["date"] if cases else None)


def not_found(site) -> Page:
    body = f"""<section class="page-hero"><div class="wrap narrow"><h1>페이지를 찾을 수 없습니다</h1>
<p class="lead">주소가 바뀌었거나 없는 페이지입니다.</p><div class="cta-row"><a class="btn" href="/">홈으로</a></div></div></section>"""
    return Page("/404.html", f'페이지를 찾을 수 없습니다 | {site["brand"]}', "", body, noindex=True, in_sitemap=False)


# ───────────────────────── 부가 파일 ─────────────────────────

def sitemap(site, pages: list[Page], today: str) -> str:
    rows = "".join(f'  <url><loc>{e(site["base_url"] + p.path)}</loc><lastmod>{p.lastmod or today}</lastmod></url>\n'
                   for p in pages if p.in_sitemap and not p.noindex)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}</urlset>\n'


def rss(site, cases, region_by, service_by, now: datetime) -> str:
    items = []
    for c in cases[:RSS_LIMIT]:
        url = f'{site["base_url"]}/cases/{c["slug"]}/'
        published = datetime.fromisoformat(c["date"]).replace(hour=9, tzinfo=KST)
        desc = f'{c["summary"]} 상태: {c["problem"]} 작업: {c["work"]}'
        items.append(f"""    <item>
      <title>{e(c["title"])}</title>
      <link>{e(url)}</link>
      <guid>{e(url)}</guid>
      <category>{e(service_by[c["service"]]["name"])}</category>
      <pubDate>{format_datetime(published)}</pubDate>
      <description>{e(desc)}</description>
    </item>""")
    if not items:
        # 사례가 아직 없으면 서비스 안내 페이지를 항목으로 (빈 RSS는 네이버가 받지 않음)
        published = datetime.fromisoformat(site.get("published", now.date().isoformat())).replace(hour=9, tzinfo=KST)
        for s in site["services"]:
            url = f'{site["base_url"]}/services/{s["slug"]}/'
            items.append(f"""    <item>
      <title>{e(s["name"])} 작업 과정 안내</title>
      <link>{e(url)}</link>
      <guid>{e(url)}</guid>
      <category>{e(s["name"])}</category>
      <pubDate>{format_datetime(published)}</pubDate>
      <description>{e(s["summary"])}</description>
    </item>""")
    title = f'{site["brand"]} 시공 사례' if cases else site["brand"]
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{e(title)}</title>
    <link>{e(site["base_url"])}/</link>
    <description>{e(site["tagline"])} 시공 기록</description>
    <language>ko</language>
    <atom:link href="{e(site["base_url"])}/rss.xml" rel="self" type="application/rss+xml"/>
    <lastBuildDate>{format_datetime(now)}</lastBuildDate>
{chr(10).join(items)}
  </channel>
</rss>
"""


WORKER = """// build.py가 생성하는 파일. 직접 고치지 말고 data/site.json 의 naver_verification 을 수정하세요.
// Cloudflare Pages는 /x.html 을 /x 로 308 리다이렉트하므로 네이버 인증 파일은 여기서 바로 200으로 응답합니다.
const NAVER_FILES = %s;
const key = (p) => p.toLowerCase().replace(/^\\/+|\\/+$/g, "").replace(/\\.html?$/, "");
export default {
  async fetch(request, env) {
    const path = key(new URL(request.url).pathname);
    for (const name of NAVER_FILES) {
      if (path === key(name)) {
        return new Response(`naver-site-verification: ${name}`, {
          headers: { "content-type": "text/html; charset=utf-8" },
        });
      }
    }
    return env.ASSETS.fetch(request);
  },
};
"""


# ───────────────────────── 빌드 ─────────────────────────

@dataclass
class Report:
    pages: int = 0
    ready: list[dict] = field(default_factory=list)
    drafts: list[tuple[dict, list[str]]] = field(default_factory=list)
    similar: list[tuple[str, str, float]] = field(default_factory=list)
    areas: object = None


def render(site, regions, cases, *, now: datetime | None = None, areas: list[dict] | None = None) -> tuple[dict[str, str], Report]:
    import area_pages
    areas = areas or []
    site = {**site, "_areas": areas}
    now = now or datetime.now(KST)
    today = now.date().isoformat()
    cases = sorted(cases, key=lambda c: (c["date"], c["slug"]), reverse=True)
    region_by = {r["slug"]: r for r in regions}
    service_by = {s["slug"]: s for s in site["services"]}
    by_region = {r["slug"]: [c for c in cases if c.get("region") == r["slug"]] for r in regions}

    report = Report()
    for r in regions:
        problems = region_problems(r, by_region[r["slug"]])
        (report.drafts.append((r, problems)) if problems else report.ready.append(r))
    ready = {r["slug"] for r in report.ready}
    cases = [place_case(c, region_by, ready, areas) for c in cases]
    for r in regions:
        by_region[r["slug"]] = [c for c in cases if c.get("region") == r["slug"]]

    pages = [home_page(site, regions, ready, cases, region_by, service_by)]
    pages += [service_page(site, s, regions, ready, cases, region_by, service_by) for s in site["services"]]
    region_main: dict[str, str] = {}
    for r in report.ready:
        page, main = region_page(site, r, by_region[r["slug"]], regions, ready, region_by, service_by)
        pages.append(page)
        region_main[r["slug"]] = text_of(main)
    if cases:
        pages.append(cases_index(site, cases, region_by, service_by))
    pages += [case_page(site, c, region_by, service_by, ready) for c in cases]
    if areas:
        area_list, report.areas = area_pages.render_areas(sys.modules[__name__], site, areas, cases, service_by)
        pages += area_list
    pages.append(not_found(site))

    for a, b in combinations(region_main, 2):
        score = similarity(region_main[a], region_main[b])
        if score > MAX_SIMILARITY:
            report.similar.append((a, b, score))

    site = {**site, "_has_cases": bool(cases)}
    files = {p.path: shell(site, p) for p in pages}
    files["/sitemap.xml"] = sitemap(site, pages, today)
    files["/rss.xml"] = rss(site, cases, region_by, service_by, now)
    files["/robots.txt"] = f'User-agent: *\nAllow: /\n\nSitemap: {site["base_url"]}/sitemap.xml\n'
    if site.get("naver_verification"):
        files["/_worker.js"] = WORKER % json.dumps(site["naver_verification"])
    report.pages = len(pages) - 1
    return files, report


def place_case(c: dict, region_by: dict, ready: set[str], areas: list[dict]) -> dict:
    """사례에 지역 이름(_place)과 링크(_place_href)를 붙입니다. area(공공데이터 동 페이지)가 있으면 그쪽을 씁니다."""
    import area_pages
    c = dict(c)
    if c.get("area"):
        sg, _, dslug = c["area"].partition("/")
        area = next((a for a in areas if a["slug"] == sg), None)
        if area is None:
            raise ValueError(f'{c["slug"]}: 없는 시군구 {sg} (data/areas.json 확인)')
        slugs = area_pages.dong_slugs(list(area_pages.group_dongs(area)))
        dong = next((d for d, s in slugs.items() if s == dslug), None)
        if dong is None:
            raise ValueError(f'{c["slug"]}: {area["name"]}에 없는 동 {dslug}')
        c.update(_place=f'{area["short"]} {dong}', _place_href=f'/areas/{sg}/{dslug}/', _area=sg, _dong=dong)
    else:
        r = region_by[c["region"]]
        c.update(_place=f'{r["group"]} {r["name"]}', _place_href=f'/areas/{r["slug"]}/' if r["slug"] in ready else None)
    return c


def write_output(files: dict[str, str], site, cases, output: Path = OUTPUT) -> None:
    if output.exists() and not (output / MARKER).exists():
        raise RuntimeError(f"{output} 는 이 스크립트가 만든 폴더가 아니라서 덮어쓰지 않습니다.")
    stage = Path(tempfile.mkdtemp(prefix="sulbi-"))
    try:
        for path, text in files.items():
            target = stage / (path.strip("/") + "/index.html" if path.endswith("/") and path != "/" else path.strip("/") or "index.html")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        for item in STATIC.iterdir():
            (shutil.copytree if item.is_dir() else shutil.copy2)(item, stage / item.name)
        for rel in used_images(site, cases):
            dest = stage / "images" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(IMAGES / rel, dest)
        (stage / MARKER).write_text("generated by sulbi_site/build.py\n", encoding="utf-8")
        if output.exists():
            shutil.rmtree(output)
        # Windows에서는 방금 만든 폴더의 rename이 백신·인덱서 때문에 거부될 수 있어 복사로 옮긴다.
        shutil.copytree(stage, output)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def print_report(report: Report) -> None:
    print(f"\n페이지 {report.pages}개 생성 → {OUTPUT}")
    print(f"\n지역 페이지: {len(report.ready)}개 생성 / {len(report.drafts)}개 대기 (내용을 채우면 자동 생성)")
    for r in report.ready:
        print(f"  [생성] {r['full_name']}")
    for r, problems in report.drafts:
        print(f"  [대기] {r['full_name']}: 필요 → {', '.join(problems)}")
    a = report.areas
    if a:
        print(f"\n공공데이터 지역 페이지: 시군구 {a.hubs}개 + 동 {a.dong_pages}개 "
              f"(단지 {a.complexes}개, 준공·세대 정보 {a.with_basic}개)")
        print(f"  단지 {__import__('area_pages').MIN_COMPLEXES}개 미만이라 제외한 동: {a.skipped_small}개, "
              f"다른 동과 너무 비슷해 제외: {len(a.skipped_similar)}개")
        if not a.with_basic:
            print("  ※ 준공 연도·세대수는 사용하지 않음 (area_pages.USE_BASIC_INFO = False)")
    if report.similar:
        print(f"\n[경고] 본문이 너무 비슷한 지역 페이지 (기준 {MAX_SIMILARITY:.0%}):")
        for a, b, s in report.similar:
            print(f"  {a} ↔ {b}: {s:.0%}")


# ───────────────────────── 배포 / 확인 ─────────────────────────

def check_live(site: dict) -> bool:
    base = site["base_url"]
    targets = [("/", None), ("/sitemap.xml", "<urlset"), ("/rss.xml", "<rss"), ("/robots.txt", "Sitemap:")]
    targets += [(f"/{n}", f"naver-site-verification: {n}") for n in site.get("naver_verification", [])]
    def fetch(url: str) -> tuple[object, str]:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; sulbi-build-check)"})
        try:
            with urllib.request.urlopen(req, timeout=20) as res:
                return res.status, res.read(4000).decode("utf-8", "replace")
        except urllib.error.HTTPError as err:
            return err.code, ""
        except OSError as err:
            return str(err), ""

    ok = True
    print("\n실제 주소 확인:")
    for path, expect in targets:
        for attempt in range(4):   # 배포 직후 반영까지 몇 초 걸릴 수 있음
            status, body = fetch(base + path)
            good = status == 200 and (expect is None or expect in body)
            if good:
                break
            time.sleep(5)
        ok &= good
        print(f"  {'OK  ' if good else 'FAIL'} {status} {base + path}")
    return ok


class PreviewHandler(SimpleHTTPRequestHandler):
    def send_error(self, code, message=None, explain=None):
        page = Path(self.directory) / "404.html"
        if code == 404 and page.exists():
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().send_error(code, message, explain)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="변기·수전·세면대 교체 지역 사이트 생성")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--serve", action="store_true", help="빌드 후 로컬 미리보기")
    mode.add_argument("--deploy", action="store_true", help="빌드 후 Cloudflare Pages 배포, 실제 주소 확인")
    parser.add_argument("--port", type=int, default=1313)
    parser.add_argument("--allow-similar", action="store_true", help="지역 페이지 유사도 경고가 있어도 진행")
    args = parser.parse_args(argv)
    try:
        site, regions, cases = load_data()
        if args.deploy:
            blockers = deploy_blockers(site, regions, cases)
            if blockers:
                print("배포 중단 — 예시 데이터가 남아 있습니다:\n - " + "\n - ".join(blockers), file=sys.stderr)
                return 2
        import area_pages
        files, report = render(site, regions, cases, areas=area_pages.load_areas(DATA))
        if report.similar and not args.allow_similar:
            print_report(report)
            print("\n빌드 중단: 지역 페이지 내용이 너무 비슷합니다. 소개글·현장 메모를 지역마다 다르게 써 주세요.", file=sys.stderr)
            return 3
        write_output(files, site, cases)
        print_report(report)
        if args.serve:
            handler = partial(PreviewHandler, directory=str(OUTPUT))
            with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
                print(f"\n미리보기: http://127.0.0.1:{args.port}/ (종료: Ctrl+C)", flush=True)
                server.serve_forever()
        elif args.deploy:
            wrangler = shutil.which("wrangler")
            if not wrangler:
                raise RuntimeError("wrangler 를 찾지 못했습니다.")
            subprocess.run([wrangler, "pages", "deploy", str(OUTPUT), "--project-name", site["cf_project"],
                            "--branch", "main", "--commit-dirty=true"], check=True)
            return 0 if check_live(site) else 4
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as err:
        print(f"실패: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
