"""공공데이터포털(국토교통부 K-apt)에서 지역별 아파트 단지 정보를 받아 data/areas/*.json 으로 저장합니다.

    python sulbi_site/fetch_areas.py            # areas.json 에 적힌 시군구 전부 (단지 목록만)
    python sulbi_site/fetch_areas.py --basic    # 준공일·세대수 등 단지 기본정보까지 (호출 많음)
    python sulbi_site/fetch_areas.py paju       # 특정 시군구만
    python sulbi_site/fetch_areas.py --sido 28  # 시도 코드로 시군구 이름·코드 확인 (새 지역 추가할 때)

서비스키는 저장소 루트의 .env 에 DATA_GO_KR_KEY=... 로 둡니다 (.gitignore 대상).
단지 기본정보(준공일·세대수) API 활용신청이 안 되어 있으면 목록만 저장하고, 신청 후 다시 실행하면 채워집니다.
받은 기본정보는 캐시해 두므로 다시 실행해도 이미 받은 단지는 호출하지 않습니다.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
AREAS_CONFIG = ROOT / "data" / "areas.json"
OUT_DIR = ROOT / "data" / "areas"

LIST_URL = "https://apis.data.go.kr/1613000/AptListService4/getSigunguAptList4"
SIDO_URL = "https://apis.data.go.kr/1613000/AptListService4/getSidoAptList4"
BASIC_URL = "https://apis.data.go.kr/1613000/AptBasisInfoServiceV6/getAphusBassInfoV6"


def service_key() -> str:
    env = REPO / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("DATA_GO_KR_KEY="):
                return line.split("=", 1)[1].strip()
    sys.exit(".env 에 DATA_GO_KR_KEY=서비스키 를 넣어 주세요.")


class NotRegistered(Exception):
    """이 API에 활용신청이 안 된 키."""


class QuotaExceeded(Exception):
    """오늘 호출 한도(개발계정 5,000건)를 다 씀."""


def call(url: str, key: str, tries: int = 5, **params) -> dict:
    query = urllib.parse.urlencode({"serviceKey": key, "_type": "json", **params})
    last = None
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(f"{url}?{query}", timeout=30) as r:
                text = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as ex:
            text = ex.read().decode("utf-8", "replace")
            if "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR" in text:
                raise QuotaExceeded(url) from None
            if ex.code in (401, 403) or "NOT_REGISTERED" in text or "ACCESS_DENIED" in text:
                raise NotRegistered(url) from None
            last = f"HTTP {ex.code}"
            time.sleep(1.5 * (attempt + 1))
            continue
        except (urllib.error.URLError, TimeoutError) as ex:
            last = ex
            time.sleep(1.5 * (attempt + 1))
            continue
        if "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR" in text:
            raise QuotaExceeded(url)
        if "SERVICE_KEY_IS_NOT_REGISTERED" in text or "SERVICE_ACCESS_DENIED" in text:
            raise NotRegistered(url)
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            last = text[:200]           # 초당 호출 제한 등: 잠깐 쉬고 다시
            time.sleep(1.5 * (attempt + 1))
            continue
        if "response" not in data:
            last = text[:200]
            time.sleep(1.5 * (attempt + 1))
            continue
        return data["response"]
    raise RuntimeError(f"호출 실패: {url} {params} ({last})")


def items_of(resp: dict) -> list[dict]:
    items = (resp.get("body") or {}).get("items") or []
    if isinstance(items, dict):            # 버전에 따라 {"item": [...]} 형태
        items = items.get("item") or []
    return [items] if isinstance(items, dict) else items


def list_complexes(key: str, sigungu_code: str) -> list[dict]:
    out, page = [], 1
    while True:
        resp = call(LIST_URL, key, sigunguCode=sigungu_code, numOfRows=1000, pageNo=page)
        items = items_of(resp)
        out += items
        total = int((resp.get("body") or {}).get("totalCount") or 0)
        if not items or len(out) >= total:
            return out
        page += 1


BASIC_FIELDS = {          # API 필드 → 저장 이름
    "kaptUsedate": "use_date",
    "kaptdaCnt": "households",
    "kaptDongCnt": "buildings",
    "codeHeatNm": "heating",
    "codeHallNm": "hall",
    "kaptBcompany": "builder",
    "codeAptNm": "kind",
    "doroJuso": "road_address",
}


def basic_info(key: str, kapt_code: str) -> dict:
    resp = call(BASIC_URL, key, tries=4, kaptCode=kapt_code)
    body = resp.get("body") or {}
    item = body.get("item") or (items_of(resp) or [{}])[0]
    out = {dst: item.get(src) for src, dst in BASIC_FIELDS.items() if str(item.get(src) or "").strip()}
    for k in ("households", "buildings"):
        try:
            out[k] = int(float(out[k]))
        except (KeyError, TypeError, ValueError):
            out.pop(k, None)
    return out


def fetch_area(key: str, area: dict, basic_ok: list[bool]) -> dict:
    path = OUT_DIR / f'{area["slug"]}.json'
    cached = {}
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        cached = {c["code"]: c for c in old.get("complexes", [])}

    complexes = []
    for it in list_complexes(key, area["code"]):
        code = it["kaptCode"]
        dong = " ".join(x for x in (it.get("as3"), it.get("as4")) if x)
        c = {"code": code, "name": it["kaptName"].strip(), "dong": dong, "bjd": it.get("bjdCode")}
        prev = cached.get(code, {})
        c.update({k: v for k, v in prev.items() if k in BASIC_FIELDS.values()})
        complexes.append(c)

    todo = [c for c in complexes if "use_date" not in c] if basic_ok[0] else []
    failed = 0

    def one(c):
        if not basic_ok[0]:
            return c, None
        try:
            return c, basic_info(key, c["code"])
        except NotRegistered:
            basic_ok[0] = False
            return c, "unregistered"
        except QuotaExceeded:
            basic_ok[0] = False
            return c, "quota"
        except RuntimeError:
            return c, "failed"

    with ThreadPoolExecutor(max_workers=1) as pool:
        for c, result in pool.map(one, todo):
            if isinstance(result, dict):
                c.update(result)
            elif result == "failed":
                failed += 1
            elif result == "unregistered":
                print("  ! 단지 기본정보 API 활용신청이 안 되어 있어 목록만 저장합니다.", flush=True)
            elif result == "quota":
                print("  ! 오늘 기본정보 호출 한도를 다 썼습니다. 내일 다시 실행하면 이어서 받습니다.", flush=True)
    if failed:
        print(f"  ! 기본정보 {failed}건 실패 (다음 실행 때 다시 시도)", flush=True)

    complexes.sort(key=lambda c: (c["dong"], c["name"]))
    data = {"slug": area["slug"], "code": area["code"], "sido": area["sido"], "name": area["name"],
            "fetched": time.strftime("%Y-%m-%d"), "complexes": complexes}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    with_basic = sum(1 for c in complexes if "use_date" in c)
    print(f'  {area["sido"]} {area["name"]}: 단지 {len(complexes)}개 (기본정보 {with_basic}개)', flush=True)
    return data


def show_sido(key: str, sido: str) -> None:
    seen: dict[str, tuple[str, int]] = {}
    page = 1
    while True:
        resp = call(SIDO_URL, key, sidoCode=sido, numOfRows=1000, pageNo=page)
        items = items_of(resp)
        for it in items:
            sg = (it.get("bjdCode") or "")[:5]
            name, n = seen.get(sg, (it.get("as2"), 0))
            seen[sg] = (name, n + 1)
        total = int((resp.get("body") or {}).get("totalCount") or 0)
        if not items or page * 1000 >= total:
            break
        page += 1
    for sg, (name, n) in sorted(seen.items()):
        print(f"{sg}  {name}  단지 {n}개")


def main(argv: list[str]) -> int:
    key = service_key()
    if argv[:1] == ["--sido"]:
        show_sido(key, argv[1])
        return 0
    with_basic = "--basic" in argv          # 기본정보(준공·세대)까지 받기. 기본은 단지 목록만.
    argv = [a for a in argv if a != "--basic"]
    config = json.loads(AREAS_CONFIG.read_text(encoding="utf-8"))
    targets = [a for a in config if not argv or a["slug"] in argv]
    basic_ok = [with_basic]
    for area in targets:
        try:
            fetch_area(key, area, basic_ok)
        except RuntimeError as ex:      # 일시적인 연결 끊김: 이 지역은 건너뛰고 다음 실행 때 다시
            print(f'  ! {area["name"]} 건너뜀 (다음 실행 때 다시): {ex}', flush=True)
        time.sleep(0.3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
