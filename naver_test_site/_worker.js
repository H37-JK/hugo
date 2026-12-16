// Cloudflare Pages가 /파일.html 을 /파일 로 308 리다이렉트하므로,
// 네이버 소유확인 파일은 리다이렉트 없이 200으로 직접 응답한다.
// 새 인증 파일을 받으면 이 목록에 파일명만 추가하면 된다.
const NAVER_FILES = ["naver0e7c782061a9aef03aacf6b5fc2ce9be.html", "naver8afcf13a35bca32fc358920fb2fcb9c8.html"];

export default {
  async fetch(request, env) {
    // .html / .htm / 확장자 없음 / 끝 슬래시 / 대소문자 차이를 모두 같은 파일로 본다.
    const key = (p) => p.toLowerCase().replace(/^\/+|\/+$/g, "").replace(/\.html?$/, "");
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
