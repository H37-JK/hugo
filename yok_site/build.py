"""yok.woorisulbie.org: 우리동네설비 욕실 증상 가이드 (정적 사이트).

python yok_site/build.py           → public_yok 생성
python yok_site/build.py --deploy  → Cloudflare Pages 'yok' 프로젝트로 배포
업체명·전화번호·서비스 이름은 sulbi_site/data/site.json에서 가져온다.
"""
import html, json, pathlib, shutil, subprocess, sys
from datetime import datetime, timezone, timedelta

ROOT = pathlib.Path(__file__).parent
OUT = ROOT.parent / "public_yok"
BASE = "https://yok.woorisulbie.org"
MAIN = json.loads((ROOT.parent / "sulbi_site/data/site.json").read_text(encoding="utf-8"))
MAIN_URL = MAIN["base_url"]
BRAND = MAIN["brand"]
PHONE = MAIN["phone"]
SERVICE_NAME = {s["slug"]: s["name"] for s in MAIN["services"]}
NAME = f"{BRAND} 욕실 증상 가이드"
DESC = "변기 막힘, 물탱크 물 흐름, 변기 밑 누수, 수전 물 떨어짐, 세면대 배수, 욕실 냄새까지. 욕실에서 자주 생기는 증상의 원인과 집에서 먼저 해볼 수 있는 방법을 정리했습니다."
NAVER_FILES = ["naverdbb71b46e55b292d84fb54daa529d5ca.html"]
PROJECT = "yok"
KST = timezone(timedelta(hours=9))
GUIDES = sorted(json.loads((ROOT / "guides.json").read_text(encoding="utf-8")), key=lambda g: g["date"], reverse=True)
e = html.escape
TEL = "tel:" + PHONE.replace("-", "")


def page(title, desc, path, body):
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{BASE}{path}">
<meta property="og:type" content="website">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{BASE}{path}">
<link rel="alternate" type="application/rss+xml" title="{e(NAME)}" href="{BASE}/rss.xml">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/style.css">
</head>
<body>
<header class="top"><div class="wrap">
<a class="logo" href="/"><span class="mark">욕</span><span><b>{e(BRAND)}</b><small>욕실 증상 가이드</small></span></a>
<a class="call" href="{TEL}">전화 {e(PHONE)}</a>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="foot"><div class="wrap">
<p><b>{e(BRAND)}</b> · 변기·수전·세면대 교체 · 전화 <a href="{TEL}">{e(PHONE)}</a></p>
<p>업체 안내와 시공 사례는 <a href="{MAIN_URL}/">{e(MAIN_URL.replace("https://", ""))}</a>에서 보실 수 있습니다.</p>
<p><a href="/">가이드 목록</a> · <a href="/rss.xml">RSS</a> · <a href="/sitemap.xml">사이트맵</a></p>
</div></footer>
</body>
</html>
"""


def ul(items, cls=""):
    return f'<ul class="{cls}">' + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>"


def guide_body(g):
    svc = g["service"]
    others = [x for x in GUIDES if x["slug"] != g["slug"]][:3]
    return f"""<article class="guide">
<p class="crumbs"><a href="/">가이드</a> › {e(g["part"])}</p>
<span class="tag tag-{e(svc)}">{e(g["part"])}</span>
<h1>{e(g["title"])}</h1>
<p class="lead">{e(g["summary"])}</p>
<section class="box"><h2>이런 원인이 많아요</h2>{ul(g["causes"])}</section>
<section class="box box-try"><h2>집에서 먼저 해볼 것</h2>{ul(g["try"], "num")}</section>
<section class="box box-call"><h2>이럴 때는 업체를 부르세요</h2>{ul(g["call"])}
<div class="cta"><a class="btn" href="{TEL}">전화 상담 {e(PHONE)}</a>
<a class="btn btn-ghost" href="{MAIN_URL}/services/{e(svc)}/">{e(SERVICE_NAME.get(svc, "작업"))} 안내 보기</a></div>
<p class="note">전화 주시면 사진으로 상태를 먼저 확인하고 방문 여부를 안내드립니다.</p></section>
<aside class="more"><h2>다른 증상</h2><ul>{"".join(f'<li><a href="/guides/{x["slug"]}/">{e(x["title"])}</a></li>' for x in others)}</ul></aside>
</article>"""


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    files = {}
    cards = "".join(
        f'<li><a class="card" href="/guides/{g["slug"]}/"><span class="tag tag-{e(g["service"])}">{e(g["part"])}</span>'
        f'<strong>{e(g["title"])}</strong><span class="sum">{e(g["summary"])}</span></a></li>' for g in GUIDES)
    home = f"""<section class="hero"><h1>욕실에 문제가 생겼나요?<br><em>증상부터</em> 확인해 보세요</h1>
<p>{e(DESC)}</p>
<p class="hero-cta"><a class="btn" href="{TEL}">바로 전화 {e(PHONE)}</a></p></section>
<h2 class="list-title">증상별 가이드</h2>
<ul class="cards">{cards}</ul>"""
    files["index.html"] = page(f"{NAME} - 변기·수전·세면대 문제 원인과 해결", DESC, "/", home)
    for g in GUIDES:
        files[f'guides/{g["slug"]}/index.html'] = page(f'{g["title"]} | {NAME}', g["summary"], f'/guides/{g["slug"]}/', guide_body(g))
    files["404.html"] = page(f"페이지를 찾을 수 없습니다 | {NAME}", "요청하신 페이지가 없습니다.", "/404",
                             '<article class="guide"><h1>페이지를 찾을 수 없습니다</h1><p><a href="/">가이드 목록으로</a></p></article>')
    urls = ["/"] + [f'/guides/{g["slug"]}/' for g in GUIDES]
    last = {"/": GUIDES[0]["date"], **{f'/guides/{g["slug"]}/': g["date"] for g in GUIDES}}
    files["sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{BASE}{u}</loc><lastmod>{last[u]}</lastmod></url>\n" for u in urls) + "</urlset>\n")

    def rfc(d):
        return datetime.strptime(d, "%Y-%m-%d").replace(hour=9, tzinfo=KST).strftime("%a, %d %b %Y %H:%M:%S %z")
    items = "".join(
        f'<item><title>{e(g["title"])}</title><link>{BASE}/guides/{g["slug"]}/</link><guid>{BASE}/guides/{g["slug"]}/</guid>'
        f'<pubDate>{rfc(g["date"])}</pubDate><description>{e(g["summary"])}</description></item>\n' for g in GUIDES)
    files["rss.xml"] = (f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{e(NAME)}</title><link>{BASE}/</link>'
        f'<description>{e(DESC)}</description><language>ko</language><lastBuildDate>{rfc(GUIDES[0]["date"])}</lastBuildDate>\n{items}</channel></rss>\n')
    files["robots.txt"] = f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n"
    for n in NAVER_FILES:
        files[n] = f"naver-site-verification: {n}"
    files["_worker.js"] = (ROOT.parent / "maroo_site/worker.js").read_text(encoding="utf-8").replace("__NAVER_FILES__", json.dumps(NAVER_FILES))
    for name in ("style.css", "favicon.svg"):
        files[name] = (ROOT / name).read_text(encoding="utf-8")
    for rel, text in files.items():
        f = OUT / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    print(f"{len(files)}개 파일 생성 → {OUT}")


if __name__ == "__main__":
    build()
    if "--deploy" in sys.argv:
        subprocess.run(f'npx wrangler pages deploy "{OUT}" --project-name {PROJECT} --branch main --commit-dirty=true',
                       shell=True, check=True)
