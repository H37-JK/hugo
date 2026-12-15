"""공공데이터(K-apt 단지 정보)로 시군구·동 출장 지역 페이지를 만듭니다.

지역 이름만 바꿔 끼운 페이지가 아니라, 그 동에 실제로 있는 아파트 단지 목록·준공 연도·세대수가 본문이 됩니다.
- 단지가 MIN_COMPLEXES 개 미만인 동은 페이지를 만들지 않고 시군구 페이지에 글자로만 표시합니다.
- 다른 동 페이지와 본문이 MAX_AREA_SIMILARITY 넘게 겹치면 그 동은 만들지 않습니다(단지 수가 많은 동부터 채택).
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from roman import slugify

MIN_COMPLEXES = 3
# 단지 기본정보(준공 연도·세대수)를 페이지에 쓸지. 공공데이터 서버가 불안정해 지금은 단지 목록만 사용합니다.
# 나중에 fetch_areas.py --basic 으로 다 받은 뒤 True 로 바꾸면 준공·세대·연식 안내가 자동으로 붙습니다.
USE_BASIC_INFO = False
BASIC_KEYS = ("use_date", "households", "buildings", "heating", "hall", "builder", "kind", "road_address")
MAX_AREA_SIMILARITY = 0.30
ERAS = [  # (시작, 끝, 이름, 설명)
    (0, 1994, "1994년 이전",
     "준공 30년 안팎의 단지입니다. 벽 속 급수관과 앵글밸브가 삭아 있는 경우가 있어, 수전을 바꿀 때 밸브 상태부터 확인하고 필요하면 함께 교체합니다."),
    (1995, 2004, "1995~2004년",
     "처음 들어간 양변기와 세면대를 그대로 쓰는 집이 많은 연식입니다. 물탱크 부속과 세면대 배수 팝업이 함께 낡아 있어 부품보다 통째 교체가 나은 경우가 많습니다."),
    (2005, 2014, "2005~2014년",
     "준공 10~20년 차로, 원홀 수전 카트리지 누수와 변기 바닥 실리콘 변색이 주된 교체 계기가 되는 연식입니다."),
    (2015, 9999, "2015년 이후",
     "비교적 새 단지라 고장보다는 절수형·비데 일체형 제품으로 바꾸는 교체가 많습니다. 하자보수 기간이 남았는지 먼저 확인해 보세요."),
]


@dataclass
class AreaReport:
    hubs: int = 0
    dong_pages: int = 0
    skipped_small: int = 0
    skipped_similar: list[tuple[str, str, float]] = field(default_factory=list)
    with_basic: int = 0
    complexes: int = 0


def load_areas(data_dir: Path) -> list[dict]:
    config_path = data_dir / "areas.json"
    if not config_path.exists():
        return []
    out = []
    for a in json.loads(config_path.read_text(encoding="utf-8")):
        path = data_dir / "areas" / f'{a["slug"]}.json'
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if not USE_BASIC_INFO:
                data["complexes"] = [{k: v for k, v in c.items() if k not in BASIC_KEYS} for c in data["complexes"]]
            out.append({**a, **data, "short": a.get("short", a["name"])})
    return out


def year_of(c: dict) -> int | None:
    d = str(c.get("use_date") or "")
    return int(d[:4]) if d[:4].isdigit() and int(d[:4]) > 1950 else None


def households(c: dict) -> int | None:
    try:
        return int(c["households"])
    except (KeyError, TypeError, ValueError):
        return None


def group_dongs(area: dict) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = defaultdict(list)
    for c in area["complexes"]:
        by[c["dong"] or area["name"]].append(c)
    return dict(sorted(by.items()))


def dong_slugs(dongs: list[str]) -> dict[str, str]:
    slugs: dict[str, str] = {}
    used: Counter = Counter()
    for d in dongs:
        s = slugify(d) or "dong"
        used[s] += 1
        slugs[d] = s if used[s] == 1 else f"{s}-{used[s]}"
    return slugs


def era_counts(complexes: list[dict]) -> list[tuple[str, str, int]]:
    out = []
    for lo, hi, label, note in ERAS:
        n = sum(1 for c in complexes if (y := year_of(c)) and lo <= y <= hi)
        if n:
            out.append((label, note, n))
    return out


def stats_sentence(place: str, complexes: list[dict]) -> str:
    n = len(complexes)
    years = sorted(y for c in complexes if (y := year_of(c)))
    hh = [h for c in complexes if (h := households(c))]
    text = f"{place}에는 공동주택관리정보시스템(K-apt)에 등록된 아파트·공동주택이 {n}개 단지 있습니다."
    if hh:
        text += f" 확인된 세대수는 모두 {sum(hh):,}세대입니다."
    if years:
        decade = Counter(y // 10 * 10 for y in years).most_common(1)[0][0]
        text += f" 준공 연도는 {years[0]}년부터 {years[-1]}년까지이고, {decade}년대에 지은 단지가 가장 많습니다."
        oldest = min((c for c in complexes if year_of(c)), key=year_of)
        newest = max((c for c in complexes if year_of(c)), key=year_of)
        if oldest is not newest:
            text += f" 가장 오래된 곳은 {oldest['name']}({year_of(oldest)}년), 가장 최근은 {newest['name']}({year_of(newest)}년)입니다."
    return text


def complex_table(b, complexes: list[dict], show_dong: bool = False) -> str:
    e = b.e
    has_basic = any(year_of(c) for c in complexes)
    rows = []
    for c in sorted(complexes, key=lambda c: (year_of(c) or 9999, c["name"])):
        cells = [f"<th>{e(c['name'])}</th>"]
        if show_dong:
            cells.append(f"<td>{e(c['dong'])}</td>")
        if has_basic:
            y, h = year_of(c), households(c)
            cells.append(f"<td>{y if y else '-'}</td><td>{f'{h:,}' if h else '-'}</td>")
        rows.append(f"<tr>{''.join(cells)}</tr>")
    head = "<th>단지명</th>" + ("<th>동</th>" if show_dong else "") + ("<th>준공</th><th>세대</th>" if has_basic else "")
    return f'<div class="table-wrap"><table class="apt"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def era_block(b, complexes: list[dict], place: str) -> str:
    eras = era_counts(complexes)
    if not eras:
        return ""
    items = "".join(f'<li><b>{b.e(label)} 준공 · {n}개 단지</b><p>{b.e(note)}</p></li>' for label, note, n in eras)
    return f'<section class="sec sec-tint"><div class="wrap narrow"><h2>{b.e(place)} 아파트 연식별로 자주 보는 교체</h2><ul class="eras">{items}</ul></div></section>'


def era_summary(b, complexes: list[dict], hub_href: str, area_name: str) -> str:
    """동 페이지용: 연식별 단지 수만 (안내 문장은 시군구 페이지에 한 번만 둬서 동마다 같은 문장이 반복되지 않게)."""
    eras = era_counts(complexes)
    if not eras:
        return ""
    chips = "".join(f'<span class="area">{b.e(label)} 준공 <small>{n}</small></span>' for label, _, n in eras)
    return (f'<h3 class="mt">연식별 단지 수</h3><div class="area-list">{chips}</div>'
            f'<p class="source">연식마다 자주 생기는 교체 사례는 <a href="{hub_href}">{b.e(area_name)} 페이지</a>에 정리해 두었습니다.</p>')


def source_note(b, area: dict) -> str:
    return (f'<p class="source">단지 정보 출처: 국토교통부 공동주택관리정보시스템(K-apt) 공공데이터, '
            f'{b.e(area.get("fetched", ""))} 기준. K-apt에 등록되지 않은 빌라·단독주택도 출장합니다.</p>')


def services_block(b, site: dict) -> str:
    svc = "".join(f'<a class="mini-svc" href="/services/{s["slug"]}/">{b.icon(s["icon"])}{b.e(s["name"])} 작업 과정</a>'
                  for s in site["services"])
    return f'<div class="other-svc">{svc}</div>'


def dong_page(b, site, area, dong, complexes, slug, links_html, dong_cases=(), service_by=None):
    e = b.e
    case_html = "".join(b.case_card(c, {}, service_by) for c in dong_cases) if dong_cases else ""
    place = f'{area["short"]} {dong}'
    full = f'{area["sido"]} {area["name"]} {dong}'
    path = f'/areas/{area["slug"]}/{slug}/'
    content = f"""
<section class="sec"><div class="wrap narrow">
  <h2>{e(dong)} 아파트 단지 ({len(complexes)}곳)</h2>
  {complex_table(b, complexes)}
  {source_note(b, area)}
  {era_summary(b, complexes, f'/areas/{area["slug"]}/', area["name"])}
</div></section>"""
    main = f"""
<section class="page-hero"><div class="wrap narrow">
  {b.breadcrumb(site, [("홈", "/"), ("출장 지역", "/areas/"), (area["name"], f'/areas/{area["slug"]}/'), (dong, None)])}
  <h1>{e(place)} 변기·수전·세면대 교체</h1>
  <p class="lead">{e(stats_sentence(dong, complexes))}</p>
  {b.cta_buttons(site)}
</div></section>
{f'<section class="sec sec-tint"><div class="wrap"><h2>{e(dong)} 시공 사례</h2><div class="case-grid">{case_html}</div></div></section>' if case_html else ''}
{content}
<section class="sec"><div class="wrap narrow">
  <h2>서비스별 안내</h2>{services_block(b, site)}
  {f'<h2 class="mt">{e(area["name"])} 다른 동</h2><div class="area-list">{links_html}</div>' if links_html else ''}
</div></section>
"""
    ld = {"@context": "https://schema.org", "@type": "Service", "name": f"{full} 변기·수전·세면대 교체",
          "provider": {"@type": "Plumber", "name": site["brand"], "telephone": site["phone"]},
          "areaServed": {"@type": "Place", "name": full},
          "serviceType": [s["name"] for s in site["services"]]}
    desc = stats_sentence(dong, complexes)[:150]
    page = b.Page(path, f'{place} 변기·수전·세면대 교체 | {site["brand"]}', desc, main + b.jsonld(ld),
                  lastmod=area.get("fetched"))
    return page, content


def hub_title(area: dict) -> str:
    prefix = {"서울특별시": "서울", "인천광역시": "인천"}.get(area["sido"])
    return f'{prefix} {area["name"]}' if prefix else area["name"]


def hub_page(b, site, area, dongs, slugs, published):
    e = b.e
    title = hub_title(area)
    chips = []
    for d, cs in dongs.items():
        if d in published:
            chips.append(f'<a class="area area-link" href="/areas/{area["slug"]}/{slugs[d]}/">{e(d)} <small>{len(cs)}</small></a>')
        else:
            chips.append(f'<span class="area">{e(d)} <small>{len(cs)}</small></span>')
    all_c = [c for cs in dongs.values() for c in cs]
    place = f'{area["sido"]} {area["name"]}'
    main = f"""
<section class="page-hero"><div class="wrap narrow">
  {b.breadcrumb(site, [("홈", "/"), ("출장 지역", "/areas/"), (area["name"], None)])}
  <h1>{e(title)} 변기·수전·세면대 교체</h1>
  <p class="lead">{e(stats_sentence(area["name"], all_c))}</p>
  {b.cta_buttons(site)}
</div></section>
<section class="sec"><div class="wrap narrow">
  <h2>{e(area["name"])} 동별 아파트</h2>
  <p>숫자는 동마다 K-apt에 등록된 단지 수입니다. 밑줄이 있는 동은 단지 목록을 따로 정리해 두었습니다.</p>
  <div class="area-list">{"".join(chips)}</div>
  {source_note(b, area)}
</div></section>
{era_block(b, all_c, area["name"])}
<section class="sec"><div class="wrap narrow"><h2>서비스별 안내</h2>{services_block(b, site)}</div></section>
"""
    ld = {"@context": "https://schema.org", "@type": "Service", "name": f"{place} 변기·수전·세면대 교체",
          "provider": {"@type": "Plumber", "name": site["brand"], "telephone": site["phone"]},
          "areaServed": {"@type": "Place", "name": place},
          "serviceType": [s["name"] for s in site["services"]]}
    return b.Page(f'/areas/{area["slug"]}/', f'{title} 변기·수전·세면대 교체 | {site["brand"]}',
                  stats_sentence(area["name"], all_c)[:150], main + b.jsonld(ld), lastmod=area.get("fetched"))


def index_page(b, site, areas):
    e = b.e
    groups: dict[str, list[dict]] = defaultdict(list)
    for a in areas:
        groups[a["sido"]].append(a)
    blocks = "".join(
        f'<div class="area-group"><h3>{e(sido)}</h3><div class="area-list">'
        + "".join(f'<a class="area area-link" href="/areas/{a["slug"]}/">{e(a["name"])} <small>{len(a["complexes"])}</small></a>' for a in items)
        + "</div></div>" for sido, items in groups.items())
    body = f"""
<section class="page-hero"><div class="wrap narrow">
  {b.breadcrumb(site, [("홈", "/"), ("출장 지역", None)])}
  <h1>출장 지역</h1>
  <p class="lead">서울·인천·경기 서북부로 출장합니다. 지역을 누르면 동별 아파트 단지 정보를 볼 수 있습니다. 숫자는 단지 수입니다.</p>
  {b.cta_buttons(site)}
</div></section>
<section class="sec"><div class="wrap"><div class="areas">{blocks}</div></div></section>
"""
    return b.Page("/areas/", f'출장 지역 | {site["brand"]}', "서울·인천·파주·고양·김포 출장 지역과 동별 아파트 단지 정보.", body)


def area_nav(b, areas) -> str:
    """홈·서비스 페이지의 '출장 지역' 블록."""
    e = b.e
    groups: dict[str, list[dict]] = defaultdict(list)
    for a in areas:
        groups[a["sido"]].append(a)
    return '<div class="areas">' + "".join(
        f'<div class="area-group"><h3>{e(sido)}</h3><div class="area-list">'
        + "".join(f'<a class="area area-link" href="/areas/{a["slug"]}/">{e(a["short"])}</a>' for a in items)
        + "</div></div>" for sido, items in groups.items()) + "</div>"


def render_areas(b, site, areas, cases=(), service_by=None) -> tuple[list, AreaReport]:
    """b = build 모듈 (Page, e, icon, breadcrumb, cta_buttons, jsonld, text_of, shingles)."""
    report = AreaReport()
    pages = []
    accepted: list[tuple[str, set]] = []
    plan = []
    for area in areas:
        dongs = group_dongs(area)
        slugs = dong_slugs(list(dongs))
        report.complexes += len(area["complexes"])
        report.with_basic += sum(1 for c in area["complexes"] if year_of(c))
        plan.append((area, dongs, slugs))

    # 1차: 동 페이지 후보를 만들고 단지가 많은 동부터 유사도 검사로 채택
    published: dict[str, set[str]] = defaultdict(set)
    case_by: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for c in cases:
        if c.get("_area"):
            case_by[(c["_area"], c["_dong"])].append(c)
            published[c["_area"]].add(c["_dong"])      # 실제 시공 사례가 있는 동은 항상 페이지를 만듭니다
    candidates = []
    for area, dongs, slugs in plan:
        for d, cs in dongs.items():
            if d in published[area["slug"]]:
                continue
            if len(cs) < MIN_COMPLEXES:
                report.skipped_small += 1
                continue
            _, content = dong_page(b, site, area, d, cs, slugs[d], "")
            candidates.append((len(cs), area["slug"], d, b.shingles(b.text_of(content))))
    for _, area_slug, d, sh in sorted(candidates, key=lambda x: -x[0]):
        worst = max(((name, len(sh & o) / len(sh | o)) for name, o in accepted if sh | o), key=lambda x: x[1],
                    default=(None, 0.0))
        if worst[1] > MAX_AREA_SIMILARITY:
            report.skipped_similar.append((f"{area_slug}/{d}", worst[0], worst[1]))
            continue
        accepted.append((f"{area_slug}/{d}", sh))
        published[area_slug].add(d)

    # 2차: 실제 페이지 생성 (다른 동 링크는 채택된 동만)
    for area, dongs, slugs in plan:
        pub = published[area["slug"]]
        for d in sorted(pub):
            links = "".join(f'<a class="area area-link" href="/areas/{area["slug"]}/{slugs[o]}/">{b.e(o)}</a>'
                            for o in sorted(pub) if o != d)
            page, _ = dong_page(b, site, area, d, dongs[d], slugs[d], links, case_by.get((area["slug"], d), ()), service_by)
            pages.append(page)
            report.dong_pages += 1
        pages.append(hub_page(b, site, area, dongs, slugs, pub))
        report.hubs += 1
    if areas:
        pages.append(index_page(b, site, areas))
    return pages, report
