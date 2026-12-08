# 변기신 · godtoilet.com 실행 안내

`godtoilet.py`와 `layouts/_default/godtoilet.html`로 만드는 독립 Hugo 사이트입니다.
기존 스크립트와 공통 `baseof.html`, 루트 `hugo.toml`을 사용하지 않습니다.

온라인 상담의 방문 지역은 기존 `ssak.html`처럼 시·도와 시·군·구를 셀렉트박스로 선택하고
상세주소를 입력합니다. 지역 페이지에서는 해당 시·도와 시·군·구를 미리 선택합니다.
기본 선택 목록은 `godtoilet.py`의 `ADDRESS_REGIONS`에 있으며, 선택한 지역 파일의 지역도 목록에 반영합니다.

## 실행

Python 3.11 이상과 Hugo 0.158 이상이 필요합니다. Python 추가 패키지는 필요 없습니다.
프로젝트 폴더에서 다음 명령을 실행합니다.

```powershell
# 로컬 빌드 (기본 서브도메인: bungie)
python godtoilet.py

# 서브도메인 직접 지정
python godtoilet.py --subdomains bungie

# 빌드 후 미리보기 (Ctrl+C로 종료)
python godtoilet.py --serve

# 포트 변경
python godtoilet.py --serve --port 1314
```

미리보기: http://127.0.0.1:1313/

운영 주소 기본값: **https://bungie.godtoilet.com/**

`godtoilet.py` 상단의 `SUBDOMAINS = ["bungie"]` 또는 `--subdomains` 옵션에서 목록을 지정합니다.
여러 개를 넣을 때는 `--subdomains bungie second third`처럼 공백으로 구분합니다.
추가한 모든 호스트는 같은 Pages 프로젝트에 연결해야 페이지 이동이 정상 동작합니다.

페이지 하단의 번호는 실제 지역·카테고리 페이지로 연결됩니다. 각 번호의 호스트를 입력한 목록에서
빌드할 때 무작위로 선택합니다. 방문할 때마다 주소를 바꾸는 방식은 아닙니다.
현재는 `bungie` 하나이므로 모든 번호가 `bungie.godtoilet.com`으로 연결됩니다.
숫자는 탐색 순서이며 URL 경로는 `/areas/지역명/카테고리/`를 사용합니다.
페이지가 많아지면 처음·끝과 현재 페이지 주변 번호만 표시합니다.
목록을 늘려도 동일 콘텐츠의 대표 URL은 첫 서브도메인으로 통일합니다.

출력 폴더: `public_godtoilet/`. 자동 생성 파일이므로 직접 수정하지 않습니다.
임시 Hugo 소스는 시스템 임시 폴더에 생성하고 빌드 후 정리합니다.
기존 출력에 `.godtoilet-generated` 표시가 없으면 덮어쓰지 않습니다.
Hugo 빌드 실패 시 기존 출력은 유지됩니다.

## 페이지 구성

**고유 지역 수 × 4개 카테고리**만 생성합니다. 공통 8개 페이지나 별도 지역 종합 페이지는 추가하지 않습니다.
현재 `dong2.txt`의 3개 지역으로 실행하면 **3 × 4 = 12개**의 콘텐츠 페이지가 생성됩니다.

| 카테고리 | 지역별 URL 예시 |
|---|---|
| 변기 | `/areas/서울특별시 은평구/toilet-clog/` |
| 세면대 | `/areas/서울특별시 은평구/basin-drain/` |
| 수전 | `/areas/서울특별시 은평구/faucet-repair/` |
| 하수구 | `/areas/서울특별시 은평구/drain-clog/` |

`dong.txt`가 있으면 우선 읽고, 없으면 기존 `dong2.txt`를 읽습니다.
`--regions-file 파일경로`로 지정한 경우 해당 파일만 사용합니다.
한 줄에 한 지역을 입력하며 빈 줄과 중복 지역은 제외합니다. 파일이 없거나 비어 있으면 오류로 중단합니다.
한글 URL은 브라우저에서 인코딩되며, 제목을 다시 뽑거나 파일 순서를 바꿔도 지역·카테고리의 URL은 유지됩니다.

각 카테고리의 `CONTENT_VARIANTS`에서 제목·소개문·준비사항·비용 안내를 독립적으로 무작위 선택합니다.
제목은 카테고리별 약 50%에 `업체`와 증상어(변기·세면대·하수구는 `막힘`, 수전은 `누수`)를 함께 포함합니다. 적용 지역은 무작위로 선택하고,
해당 제목은 `KEYWORD_TITLES`의 카테고리별 문안에서 고릅니다. 나머지는 기존 제목 문안을 사용합니다.
네이버 스팸 정책(키워드 반복·남용)을 고려해 비율을 낮췄습니다. 비율은 `TITLE_KEYWORD_PERCENT = 50`으로 조절하며, 소수점은 올림하여 작은 빌드에서도 비율을 보장합니다.
검색 제목, 화면 H1, Open Graph 제목에 같은 문안이 반영되며 페이지 URL과 개수는 바뀌지 않습니다.
증상·관찰 항목·FAQ의 순서도 해당 카테고리 안에서 바뀌며, 작업 절차의 순서는 유지합니다.
문안과 작업 사진은 Python으로 빌드할 때 선택되어 HTML에 저장되며 방문할 때마다 변하지 않습니다.
지역명은 제목·H1·설명·소개문·상담 폼에 반영하고, 같은 지역의 다른 3개 카테고리로 연결합니다.
방문 지역 셀렉트박스와 상담 서비스는 현재 페이지 기준으로 미리 선택합니다.

루트 `/`는 실제 홈페이지(`layouts/_default/godtoilet_home.html`)입니다. 제목은 브랜드명으로 시작하고,
상담 분야와 모든 지역·카테고리 페이지 링크를 보여줍니다. 리다이렉트(`_redirects`)는 더 이상 만들지 않습니다.
파비콘(`favicon.svg`)을 함께 생성하고, 각 페이지의 og:image는 그 페이지 갤러리의 첫 작업 사진입니다.
사이트맵에는 빌드 시각을 `lastmod`로 넣고, RSS 항목에는 본문 전체(증상·작업 절차·준비사항·비용·FAQ)를 담습니다.

`canonical`, Open Graph URL, sitemap, robots.txt는 목록의 첫 서브도메인을 사용합니다.
RSS 등록 주소는 `https://bungie.godtoilet.com/index.xml`, 사이트맵 등록 주소는
`https://bungie.godtoilet.com/sitemap.xml`입니다. RSS에는 생성 순서상 앞의 최대 50개 페이지의 실제 제목·설명·대표 URL을
담으며(`RSS_ITEM_LIMIT = 50`), 전체 페이지 목록은 사이트맵에 유지합니다. Python 빌드마다 함께 갱신하며
별도 홈 HTML이나 추가 콘텐츠 페이지는 만들지 않습니다.
페이지네이션은 입력한 서브도메인 목록과 실제 페이지 경로만 사용합니다.
일반 메뉴는 현재 호스트의 상대 경로를 사용합니다.
검색엔진의 색인·순위·중복 판정 결과를 보장하는 기능은 아닙니다.

## 수정할 위치

- 브랜드·전화·상담 주소: `godtoilet.py`의 `BRAND`, `PHONE`, `KAKAO`, `FORM` (템플릿 브랜드 표시는 설정에서 가져옵니다)
- 카테고리 기본 설명: `godtoilet.py`의 `SERVICES`
- 카테고리별 무작위 문안: `godtoilet.py`의 `CONTENT_VARIANTS`
- 화면·스타일·폼 처리: `layouts/_default/godtoilet.html`
- 지역 페이지 생성 목록: `dong.txt` 우선, 없으면 `dong2.txt`, 또는 `--regions-file 파일경로`
- 대표 이미지: `static/images/ssak/1.jpg` (`HERO_IMAGE`). 페이지 대표 이미지와 Open Graph 이미지로 사용합니다.
- 작업 갤러리: `static/images/work/`의 JPG/JPEG/PNG/WebP 중 페이지마다 중복 없이 6장 선택 (`WORK_IMAGE_COUNT`). 파일이 6장보다 적으면 있는 사진만 표시합니다.
- 사진은 Python으로 새로 빌드할 때 선택합니다. 이전 화면이 캐시에 남아 있어도 이미지가 깨지지 않도록 `work/`의 지원 이미지 파일 전체를 출력 폴더에 복사합니다. 브라우저 새로고침만으로 사진을 다시 뽑지는 않습니다.
- 증상별 관찰·상담 안내: `godtoilet.py`의 `CHECKPOINTS`

## 기존 사이트와 콘텐츠 구분

업체명은 **변기신**이며 제목·헤더·푸터·Open Graph·상담 접수 데이터에 반영합니다.
요청에 따라 `ssak/1.jpg` 대표 이미지와 `work/`의 공용 작업 사진을 사용합니다.
서비스마다 관찰할 지점과 상담에 전달할 내용을 별도로 작성했습니다.

테스트는 기존 두 스크립트의 서비스 설명 문장 중 공백 제외 25자 이상의 문장이
새 페이지에 그대로 포함되지 않았는지 확인합니다. 이 검사는 알려진 문장의 재사용을
방지하는 회귀 검사이며, 검색엔진의 의미상 유사도·색인·중복 판정 기준은 아닙니다.
전화와 카카오톡·Formspree 연결은 요청대로 기존 상담 창구를 유지합니다.

상담 주소는 `ssak.html`에서 가져왔습니다.

- 전화: `0507-1326-6763`
- 카카오톡: `https://open.kakao.com/o/sHNNi3Fi`
- 온라인 상담 POST: `https://formspree.io/f/xykaagko`

온라인 상담은 필수 항목·동의를 검사하고, 중복 클릭을 막고, 실패 시 입력을 유지합니다.
Formspree 계정의 새 도메인 허용·수신 설정에 따라 실제 접수 가능 여부가 달라질 수 있습니다.
개발 검증에서는 실제 상담을 전송하지 않고 성공·실패 응답을 모의 처리합니다.

## Cloudflare Pages 배포

도메인 구매와 DNS 연결은 별도입니다. Wrangler 설치·로그인과 Pages 프로젝트를 준비한 뒤 실행합니다.

```powershell
wrangler login
wrangler pages project create bungie
python godtoilet.py --deploy --project-name bungie
```

Cloudflare Pages의 해당 프로젝트에서 **Custom domains**에 `bungie.godtoilet.com`을 연결합니다.
이미 `bungie` 프로젝트가 있으면 생성 명령은 생략합니다.
`--project-name`을 생략하면 첫 서브도메인을 프로젝트명으로 사용합니다.
현재는 `python godtoilet.py --deploy`만 실행해도 `bungie` 프로젝트에 업로드합니다.
`--deploy` 없이 실행하면 로컬 HTML 생성만 하며 Cloudflare 업로드는 하지 않습니다.
스크립트는 DNS나 사용자 지정 도메인을 자동 변경하지 않습니다.

다른 도메인이 필요하면 다음처럼 지정할 수 있습니다.

```powershell
python godtoilet.py --domain example.com
```

네이버·Google 소유권 확인 파일은 `static/godtoilet/`에 넣습니다.
이 폴더의 `naver*.html`, `google*.html` 인증 파일만 추가 복사하며 다른 브랜드의 인증 파일은 포함하지 않습니다.

## 검증

```powershell
python -m unittest discover -s tests -p test_godtoilet.py -v
```

지역 3개에서 정확히 12개 생성, 카테고리별 문안 선택, 생성 결과의 URL, 링크·이미지 복사, sitemap, 상담 주소, 서브도메인 목록 선택과 이미 생성된 소스의 Hugo 재빌드 재현성을 확인합니다.
