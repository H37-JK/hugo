// pagedev-33r.pages.dev → woorisulbie.org 이사 (2026-12-21).
// 모든 주소를 같은 경로의 새 도메인으로 301 이동시킨다.
// 옛 네이버 소유확인 파일만은 그대로 200으로 응답해서, 옛 등록도 유지되게 한다.
// 배포: npx wrangler pages deploy sulbi_site/old_domain_redirect --project-name pagedev --branch main
const NEW_ORIGIN = "https://woorisulbie.org";
const OLD_NAVER_FILES = ["naver1d53e9c68192612166b284b5a69c64df.html", "naver0e9638fd0630ae3590216adf6e1d80c4.html"];

export default {
  async fetch(request) {
    const url = new URL(request.url);
    const key = (p) => p.toLowerCase().replace(/^\/+|\/+$/g, "").replace(/\.html?$/, "");
    for (const name of OLD_NAVER_FILES) {
      if (key(url.pathname) === key(name)) {
        return new Response(`naver-site-verification: ${name}`, { headers: { "content-type": "text/html; charset=utf-8" } });
      }
    }
    return Response.redirect(NEW_ORIGIN + url.pathname + url.search, 301);
  },
};
