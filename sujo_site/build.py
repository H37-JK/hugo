"""sujo.woorisulbie.org 용 정적 사이트 생성기 (아쿠아리움 수조 관리 노트).

python sujo_site/build.py           → public_sujo 생성
python sujo_site/build.py --deploy  → Cloudflare Pages 'sujo' 프로젝트로 배포
"""
import html, json, pathlib, shutil, subprocess, sys
from datetime import datetime, timezone, timedelta

ROOT = pathlib.Path(__file__).parent
OUT = ROOT.parent / "public_sujo"
BASE = "https://sujo.woorisulbie.org"
NAME = "물결 수조 노트"
DESC = "집에서 물고기와 수초를 키우는 수조를 건강하게 유지하는 방법을 정리한 노트입니다. 물잡이, 환수, 이끼, 수온처럼 기본부터 다룹니다."
NAVER_FILES = ["naverf4e4ec35e07027fba4aa76b8281b5069.html"]
PROJECT = "sujo"
KST = timezone(timedelta(hours=9))

POSTS = json.loads((ROOT / "posts.json").read_text(encoding="utf-8"))
e = html.escape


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
<link rel="alternate" type="application/rss+xml" title="{NAME}" href="{BASE}/rss.xml">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/style.css">
</head>
<body>
<header class="top"><div class="wrap">
<a class="logo" href="/">🐠 {NAME}</a>
<nav><a href="/">글 목록</a><a href="/about/">소개</a></nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="wrap foot">© 2026 {NAME} · <a href="/rss.xml">RSS</a> · <a href="/sitemap.xml">사이트맵</a></footer>
</body>
</html>
"""


def post_body(p):
    parts = [f'<p class="meta">{p["date"]} · {e(p["category"])}</p>', f'<h1>{e(p["title"])}</h1>', f'<p class="lead">{e(p["summary"])}</p>']
    for sec in p["sections"]:
        parts.append(f'<h2>{e(sec["h"])}</h2>')
        for para in sec.get("p", []):
            parts.append(f"<p>{e(para)}</p>")
        if sec.get("ul"):
            parts.append("<ul>" + "".join(f"<li>{e(x)}</li>" for x in sec["ul"]) + "</ul>")
    others = [q for q in POSTS if q["slug"] != p["slug"]][:3]
    parts.append('<aside class="more"><h2>다른 글</h2><ul>' + "".join(
        f'<li><a href="/posts/{q["slug"]}/">{e(q["title"])}</a></li>' for q in others) + "</ul></aside>")
    return "<article>" + "\n".join(parts) + "</article>"


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    files = {}
    posts = sorted(POSTS, key=lambda p: p["date"], reverse=True)
    cards = "".join(
        f'<li class="card"><a href="/posts/{p["slug"]}/"><span class="meta">{p["date"]} · {e(p["category"])}</span>'
        f'<strong>{e(p["title"])}</strong><span>{e(p["summary"])}</span></a></li>' for p in posts)
    files["index.html"] = page(f"{NAME} - 물잡이·환수·이끼·수온 관리 기초", DESC, "/",
        f'<section class="hero"><h1>{NAME}</h1><p>{e(DESC)}</p></section><ul class="cards">{cards}</ul>')
    about = ("<article><h1>소개</h1>"
             "<p>물결 수조 노트는 집에서 작은 수조를 꾸리며 알게 된 기본기를 정리하는 개인 노트입니다.</p>"
             "<p>어종과 수조 환경마다 맞는 조건이 다르기 때문에 여기 적은 내용은 출발점으로 삼고, 수질 검사와 물고기 상태를 보면서 조절하시길 권합니다.</p>"
             "<p>새 글이 올라오면 <a href=\"/rss.xml\">RSS</a>로 받아 보실 수 있습니다.</p></article>")
    files["about/index.html"] = page(f"소개 | {NAME}", "물결 수조 노트를 소개합니다.", "/about/", about)
    for p in posts:
        files[f'posts/{p["slug"]}/index.html'] = page(f'{p["title"]} | {NAME}', p["summary"], f'/posts/{p["slug"]}/', post_body(p))
    files["404.html"] = page(f"페이지를 찾을 수 없습니다 | {NAME}", "요청하신 페이지가 없습니다.", "/404",
                             '<article><h1>페이지를 찾을 수 없습니다</h1><p><a href="/">처음으로 돌아가기</a></p></article>')

    urls = ["/", "/about/"] + [f'/posts/{p["slug"]}/' for p in posts]
    last = {"/": posts[0]["date"], "/about/": posts[-1]["date"]}
    last.update({f'/posts/{p["slug"]}/': p["date"] for p in posts})
    files["sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{BASE}{u}</loc><lastmod>{last[u]}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    def rfc(d):
        return datetime.strptime(d, "%Y-%m-%d").replace(hour=9, tzinfo=KST).strftime("%a, %d %b %Y %H:%M:%S %z")
    items = "".join(
        f'<item><title>{e(p["title"])}</title><link>{BASE}/posts/{p["slug"]}/</link><guid>{BASE}/posts/{p["slug"]}/</guid>'
        f'<pubDate>{rfc(p["date"])}</pubDate><description>{e(p["summary"])}</description></item>\n' for p in posts)
    files["rss.xml"] = (f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{NAME}</title><link>{BASE}/</link>'
        f'<description>{e(DESC)}</description><language>ko</language><lastBuildDate>{rfc(posts[0]["date"])}</lastBuildDate>\n{items}</channel></rss>\n')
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
    return urls


if __name__ == "__main__":
    build()
    if "--deploy" in sys.argv:
        subprocess.run(f'npx wrangler pages deploy "{OUT}" --project-name {PROJECT} --branch main --commit-dirty=true',
                       shell=True, check=True)
