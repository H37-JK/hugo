"""바로뚫음(baroddul.com) 사이트 생성·배포.

사이트마다 dong_baroddul_<사이트>.txt 에 적힌 실제 출장 지역만 페이지로 만듭니다.
지역 x 5개 작업(변기/싱크대/세면대/하수구·배관/수전) 페이지 + 홈 페이지.

사용법:
  python baroddul.py                         # 3개 사이트 빌드 후 Cloudflare Pages 배포
  python baroddul.py --no-deploy             # 빌드만 (public_<사이트>_baroddul.com)
  python baroddul.py --sites seouldo         # 일부 사이트만
"""
import argparse
import hashlib
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DOMAIN = "baroddul.com"
SITES = ["gyungido", "pajudo", "seouldo"]
BRAND = "바로뚫음"
PHONE = "010-8681-6763"
FORM = "https://formspree.io/f/mzdnoanl"
TEMPLATE = ROOT / "layouts" / "_default" / "baroddul.html"
HOME_TEMPLATE = ROOT / "layouts" / "_default" / "baroddul_home.html"
HERO_IMAGE = "/images/baroddul/1.png"
MARKER = ".baroddul-generated"
WORK_IMAGE_COUNT = 6
# 네이버 '키워드 반복·남용' 방지: 제목 중 키워드형('OO 막힘 업체') 비율
TITLE_KEYWORD_PERCENT = 50
FAVICON_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><rect width="96" height="96" rx="48" fill="#0b1f4d"/>'
               '<text x="48" y="64" font-size="50" font-weight="900" text-anchor="middle" fill="#ffd400" '
               'font-family="system-ui,sans-serif">뚫</text></svg>\n')


def photo_range(start, end):
    return [f"{n}.jpg" for n in range(start, end + 1)]


# 블로그 작업 사진 번호 -> 작업 종류 (static/images/work). 없는 종류는 전체 사진에서 고릅니다.
SERVICES = [
    {"slug": "toilet", "name": "변기 막힘", "category": "변기", "keys": ["변기"],
     "photos": photo_range(31, 35) + photo_range(74, 86),
     "titles": ["{region} 변기 막힘, 장비로 원인부터 확인하고 뚫어드립니다", "{region} 변기 물이 안 내려갈 때 상담 안내",
                "{region} 변기 막힘·물탱크 부속 수리 상담", "{region} 변기가 넘치기 직전이라면 먼저 확인할 것"],
     "keyword_titles": ["{region} 변기 막힘 업체", "{region} 변기 막힘 뚫음 업체 상담", "{region} 변기막힘 출장 수리"],
     "intro": "물이 천천히 빠지거나 넘칠 듯 차오르는 변기 막힘을 스프링 장비와 석션으로 해결합니다."},
    {"slug": "sink", "name": "싱크대 막힘", "category": "싱크대", "keys": ["싱크대"],
     "photos": photo_range(9, 13) + photo_range(25, 30) + photo_range(36, 41),
     "titles": ["{region} 싱크대 물이 고일 때, 배수관 막힘 상담", "{region} 싱크대 배수 불량·역류 점검 안내",
                "{region} 주방 싱크대 막힘과 수전 교체 상담", "{region} 싱크대 하수구 냄새와 막힘 해결 안내"],
     "keyword_titles": ["{region} 싱크대 막힘 업체", "{region} 싱크대 막힘 뚫음 업체 상담", "{region} 싱크대막힘 출장 수리"],
     "intro": "기름때와 음식물 찌꺼기로 좁아진 주방 배수관을 내시경으로 확인하고 뚫어드립니다."},
    {"slug": "basin", "name": "세면대 막힘", "category": "세면대", "keys": ["세면대"],
     "photos": photo_range(1, 8) + photo_range(14, 18) + photo_range(42, 50) + photo_range(63, 73),
     "titles": ["{region} 세면대 물이 안 빠질 때 상담 안내", "{region} 세면대 배수구·트랩 막힘 점검",
                "{region} 세면대 막힘과 팝업·트랩 교체 상담", "{region} 세면대 교체·배수 수리 안내"],
     "keyword_titles": ["{region} 세면대 막힘 업체", "{region} 세면대 막힘 뚫음 업체 상담", "{region} 세면대막힘 출장 수리"],
     "intro": "머리카락과 비누 찌꺼기로 막힌 세면대 배수구, 트랩, 팝업을 점검하고 정리합니다."},
    {"slug": "drain", "name": "하수구·배관 막힘", "category": "하수구", "keys": ["하수구", "배관"],
     "photos": [],
     "titles": ["{region} 하수구 역류·냄새, 배관 내시경 점검 안내", "{region} 욕실·베란다 하수구 막힘 상담",
                "{region} 배수관 막힘과 고압 세척 상담", "{region} 하수구 물이 역류할 때 확인할 것"],
     "keyword_titles": ["{region} 하수구 막힘 업체", "{region} 하수구 막힘 뚫음 업체 상담", "{region} 배관막힘 출장 수리"],
     "intro": "욕실·베란다 하수구 역류와 악취를 배관 내시경으로 원인부터 찾아 해결합니다."},
    {"slug": "faucet", "name": "수전 교체·누수", "category": "수전", "keys": ["수전"],
     "photos": photo_range(19, 30) + photo_range(51, 62),
     "titles": ["{region} 수전 누수·교체 상담 안내", "{region} 수도꼭지 물샘, 카트리지 교체 상담",
                "{region} 주방·욕실 수전 교체 설치 안내", "{region} 샤워수전·세면대 수전 교체 상담"],
     "keyword_titles": ["{region} 수전 교체 업체", "{region} 수전 누수 수리 업체 상담", "{region} 수전교체 출장 설치"],
     "intro": "물이 새거나 온수 조절이 안 되는 수전을 점검하고, 맞는 규격으로 수리·교체합니다."},
]

SERVICE_DESCRIPTIONS = {
    "변기": [
        "변기 막힘은 배관 내 이물질이 주원인입니다. 최신 장비로 막힘을 완벽하게 해결합니다.",
        "오래된 변기 부속품 교체로 물 내림 소음을 해결하고 수명을 늘려드립니다.",
        "변기 하단 누수나 흔들림은 즉시 보수하지 않으면 큰 피해를 줄 수 있습니다. 전문 수리팀이 대기 중입니다.",
        "변기 배관 악취 차단, 완벽한 시공으로 쾌적한 화장실 환경을 만들어 드립니다.",
        "최신형 절수형 변기 설치, 정직한 비용으로 도와드립니다.",
        "변기 문제 어떤 문제든 완벽하게 해결 해드립니다.",
        "각종 변기 막힘 문제 시원하게 해결 해드립니다",
        "휴지, 플라스틱, 장난감 등 변기에 빠진 각종 이물질 완벽 뚫음",
        "이물질로 인한 변기막힘 완벽 해결",
        "변기 문제 빠르게 해결 해드립니다.",
        "물을 내려도 수위가 천천히 빠진다면 변기 트랩 안쪽이 반쯤 막힌 상태일 수 있습니다.",
        "뚫어뻥으로도 해결되지 않는 변기 막힘은 스프링 장비로 트랩 깊숙한 곳까지 뚫어드립니다.",
        "변기 물탱크에서 물이 계속 흐르는 소리가 난다면 필밸브나 플러시밸브 점검이 필요합니다.",
        "변기 레버가 헛돌거나 물이 약하게 내려가는 증상, 부속 교체로 간단히 해결됩니다.",
        "물티슈와 생리대는 물에 풀리지 않아 변기 막힘의 대표적인 원인이 됩니다.",
        "변기 바닥 실리콘이 누렇게 변했다면 재시공으로 위생과 미관을 함께 잡을 수 있습니다.",
        "변기와 바닥 사이로 물이 스민다면 정화조 연결부 패킹 손상을 의심해 보셔야 합니다.",
        "아이가 장난감을 빠뜨린 변기도 변기를 탈거해 이물질을 직접 꺼내드립니다.",
        "변기 시트와 커버 교체, 비데 설치까지 한 번의 방문으로 처리해 드립니다.",
        "금이 간 변기는 갑자기 파손될 수 있어 빠른 교체를 권해드립니다.",
        "원피스 변기, 투피스 변기 등 욕실 구조에 맞는 제품으로 교체해 드립니다.",
        "변기 물이 넘칠 듯 차오른다면 더 이상 물을 내리지 마시고 바로 연락 주세요.",
        "변기 배수구에서 올라오는 냄새는 바닥 플랜지 밀착 불량이 원인인 경우가 많습니다.",
        "오래 사용한 변기 물탱크 부속을 일체형 부속으로 교체해 고장을 줄여드립니다.",
        "변기 고정 볼트가 헐거워져 흔들린다면 재고정 작업으로 안전하게 마무리합니다.",
        "변기 막힘 작업 후 물 내림 테스트를 여러 번 진행해 완전히 뚫린 것을 확인해 드립니다.",
        "고양이 모래나 음식물을 변기에 버리면 배관 안에서 굳어 심한 막힘을 일으킵니다.",
        "절수형 변기로 교체하면 한 번 물 내림에 쓰이는 물의 양을 줄일 수 있습니다.",
        "변기 하단 벽배수, 바닥배수 구조를 확인한 뒤 맞는 방식으로 시공해 드립니다.",
        "변기 물이 자꾸 저절로 내려간다면 물탱크 내부 고무패킹이 마모된 경우가 많습니다.",
        "상가 화장실 변기 막힘도 영업 시간에 지장이 없도록 신속하게 처리해 드립니다.",
        "변기 교체 시 기존 변기 철거와 폐기물 처리까지 함께 진행해 드립니다.",
        "화장실 리모델링 없이 변기만 새것으로 바꿔도 욕실 분위기가 확 달라집니다."
    ],
    "세면대": [
        "세면대 배수구 막힘, 머리카락과 이물질을 완벽히 제거합니다.",
        "세면대 수전에서 물이 샌다면 즉시 교체하세요. 고급 수전으로 깔끔하게 설치해 드립니다.",
        "세면대 하부 배관 부식 및 누수, 신속하고 정확하게 점검하여 수리합니다.",
        "세면대 팝업 및 트랩 교체, 물 빠짐이 시원하도록 해결합니다.",
        "세면대 벽면 타일 마감 보수 및 꼼꼼한 설치 서비스.",
        "세면대 고장 완벽 해결 해드립니다",
        "세면대 뚫음 문제 완벽 해결 해드립니다",
        "세면대 고장 문제 즉시 해결",
        "세면대 타일 보수 서비스",
        "세면대 고장 문제 바로 해결",
        "세면대 물이 고였다가 천천히 빠진다면 팝업 아래에 머리카락이 엉켜 있는 경우가 대부분입니다.",
        "세면대 S트랩, P트랩 교체로 배수 불량과 하수구 냄새를 함께 잡아드립니다.",
        "세면대가 벽에서 떨어질 듯 흔들린다면 고정 브라켓 보강이 필요합니다.",
        "금이 가거나 깨진 세면대는 날카로운 파편으로 다칠 수 있어 교체를 권해드립니다.",
        "탑볼 세면대, 반다리 세면대, 긴다리 세면대 등 원하시는 형태로 교체해 드립니다.",
        "세면대 하부장 안쪽이 젖어 있다면 배수 호스 연결부를 먼저 점검해야 합니다.",
        "치약 찌꺼기와 비누 때가 쌓이면 세면대 배수관이 점점 좁아집니다.",
        "세면대 팝업 버튼이 눌리지 않거나 내려가지 않는 고장도 부품 교체로 해결됩니다.",
        "세면대 오버플로우 구멍에서 냄새가 난다면 내부 청소와 점검이 필요합니다.",
        "세면대와 벽 사이 실리콘 틈으로 물이 스며들지 않도록 깔끔하게 재시공해 드립니다.",
        "세면대 교체와 함께 수전, 배수구, 트랩까지 새것으로 맞춰 설치할 수 있습니다.",
        "세면대 배수구에 반지나 귀걸이를 빠뜨렸다면 트랩을 분리해 찾아드립니다.",
        "오래된 세면대의 누런 물때는 세척으로도 한계가 있어 교체가 더 경제적일 수 있습니다.",
        "세면대 수도 밸브가 잠기지 않는다면 앵글밸브 교체가 함께 필요합니다.",
        "욕실 크기에 맞는 세면대 사이즈를 현장에서 측정한 뒤 추천해 드립니다.",
        "세면대 배관을 벽 안쪽까지 내시경으로 확인해 반복되는 막힘의 원인을 찾습니다.",
        "세면대 하부 배관 플렉시블 호스를 교체해 미세 누수를 예방해 드립니다.",
        "세면대 물이 역류해 올라온다면 공용 배관 쪽 막힘일 수 있어 정밀 점검이 필요합니다.",
        "세면대를 분리해야 하는 작업도 원래대로 깔끔하게 재설치해 드립니다.",
        "세면대 막힘 작업 후 물을 가득 채워 한 번에 빠지는지 직접 확인시켜 드립니다.",
        "상가, 사무실, 식당 화장실 세면대도 동일하게 출동해 작업해 드립니다."
    ],
    "수전": [
        "노후된 수전에서 발생하는 누수, 전문 기술로 완벽하게 해결합니다.",
        "주방 및 욕실 수전 교체, 최신 디자인으로 공간의 품격을 높여보세요.",
        "수전 호스 노후화, 수압 저하 등 다양한 문제를 정밀 점검합니다.",
        "수전 연결부 누수 차단 및 패킹 교체 전문.",
        "수전 연결부 수리 완벽하게 해드립니다.",
        "수전 문제가 악취로 이어집니다.",
        "수전 고장 신속하게 해결 해드립니다.",
        "수전 고장, 막힘, 뚫음 바로 해결 해드립니다.",
        "수전을 잠가도 물이 똑똑 떨어진다면 내부 카트리지 마모가 원인인 경우가 많습니다.",
        "냉수와 온수 조절이 잘 되지 않는 수전은 카트리지 교체로 해결할 수 있습니다.",
        "해바라기 샤워수전 설치로 욕실 샤워 환경을 시원하게 바꿔드립니다.",
        "주방 수전 헤드가 늘어나지 않거나 고정되지 않는다면 풀아웃 호스 교체가 필요합니다.",
        "벽 안쪽 수전 연결부에서 물이 샌다면 타일 아래 누수로 이어질 수 있어 빠른 조치가 필요합니다.",
        "욕조 수전, 샤워 수전, 세면대 수전 등 위치별로 맞는 제품을 추천해 드립니다.",
        "수전 토수구에 석회가 끼면 물줄기가 갈라지고 수압이 약해집니다.",
        "수전 레버가 뻑뻑하거나 헐거워졌다면 내부 부품이 마모된 신호입니다.",
        "수전 교체 시 앵글밸브와 연결 호스까지 함께 점검해 누수 위험을 줄여드립니다.",
        "녹물이 나오는 수전은 배관 상태까지 확인한 뒤 교체 여부를 안내해 드립니다.",
        "원홀, 투홀 등 기존 타공 구조에 맞춰 수전을 교체해 드립니다.",
        "샤워기 호스와 헤드 교체만으로도 수압 체감이 크게 달라질 수 있습니다.",
        "겨울철 동파로 갈라진 수전도 신속하게 교체해 드립니다.",
        "수전 아래 하부장이 젖어 있다면 냉온수 공급 호스 연결 상태를 점검해야 합니다.",
        "절수형 수전으로 교체하면 생활 속 물 사용량을 줄이는 데 도움이 됩니다.",
        "벽붙이형 주방 수전과 싱크대 상판형 수전 모두 시공 가능합니다.",
        "수전 교체 후 냉온수 방향과 누수 여부를 함께 확인한 뒤 마무리합니다.",
        "욕실 수전 교체로 오래된 욕실도 한결 깔끔한 분위기로 바뀝니다.",
        "온수가 늦게 나오는 문제는 수전보다 배관 쪽 점검이 필요한 경우도 있습니다.",
        "수전 고정 너트가 풀려 흔들리는 문제도 재고정으로 간단히 해결해 드립니다.",
        "식당, 카페 등 업소용 주방 수전 교체도 출동 가능합니다."
    ],
    "배관": [
        "배관 내 기름 슬러지 제거, 막힘 문제를 뿌리부터 뽑습니다.",
        "노후 배관 교체 및 점검, 아랫집 피해 예방을 위해 즉시 조치하세요.",
        "배관 악취의 원인, 배관 트랩 설치로 100% 차단해 드립니다.",
        "배관 누수 정밀 탐지, 최첨단 장비로 원인을 정확히 찾아 수리합니다.",
        "고압 세척을 통한 배관 내부 스케일링, 원활한 배수를 약속합니다.",
        "기름 슬러지가 악취의 원인입니다",
        "배관 빠르게 해결하지 않으면 악취의 원인 입니다.",
        "배관 내시경 카메라로 막힘 위치와 상태를 화면으로 직접 보여드립니다.",
        "오래된 아파트는 주방 공용 배관에 기름때가 쌓여 여러 세대가 함께 역류하기도 합니다.",
        "배관에서 꾸르륵 소리가 난다면 공기 흐름이 막혀 배수가 원활하지 않다는 신호입니다.",
        "아랫집 천장에 물 자국이 생겼다면 우리 집 배관 누수를 먼저 확인해야 합니다.",
        "철 배관은 오래되면 내부가 부식돼 녹물과 누수가 함께 생길 수 있습니다.",
        "PVC 배관 연결부가 빠지거나 갈라진 부분을 찾아 부분 교체로 보수해 드립니다.",
        "겨울철 동파된 배관은 해빙 작업 후 손상 부위를 확인해 보수합니다.",
        "배관 누수는 수도 계량기 확인만으로도 어느 정도 여부를 판단할 수 있습니다.",
        "배관 고압 세척은 배관 벽에 붙은 찌꺼기까지 씻어내 재발을 줄여줍니다.",
        "베란다 세탁기 배관에서 거품이 역류한다면 세제 찌꺼기가 쌓인 경우가 많습니다.",
        "식당과 상가 배관은 기름 사용량이 많아 정기적인 세척이 필요합니다.",
        "배관 교체 전 내시경 점검으로 꼭 필요한 구간만 교체해 비용을 줄여드립니다.",
        "바닥 아래 매립 배관 누수도 탐지 장비로 위치를 찾아 최소한으로 철거해 수리합니다.",
        "배관 연결부 보온재가 없으면 겨울철 동파 위험이 높아집니다.",
        "배관 막힘을 화학 약품으로만 해결하려 하면 배관이 손상될 수 있습니다.",
        "주택, 빌라, 아파트, 상가 등 건물 구조에 맞춰 배관 작업을 진행합니다.",
        "배관 작업 후 물을 충분히 흘려보내 배수가 원활한지 마지막까지 확인합니다.",
        "오래된 배관의 녹물은 수도 배관 교체나 세척으로 개선할 수 있습니다.",
        "배관에서 물 새는 소리가 들린다면 벽 안쪽 누수를 의심해 보셔야 합니다.",
        "배관 역류로 바닥이 젖었다면 추가 피해가 생기기 전에 바로 연락 주세요."
    ],
    "싱크대": [
        "싱크대 배수구 막힘은 음식물 찌꺼기가 원인인 경우가 많습니다. 전문가의 석션 작업으로 완벽하게 해결해 드립니다.",
        "오래된 싱크대 수전에서 누수가 발생한다면 교체가 정답입니다. 최신형 수전으로 깔끔하게 설치해 드립니다.",
        "싱크대 배관에서 올라오는 악취, 배관 트랩 설치만으로도 확실하게 차단할 수 있습니다.",
        "싱크대 하부장 누수는 아랫집 피해로 이어질 수 있습니다. 즉시 점검하여 원인을 찾아 수리합니다.",
        "싱크대 상판 코팅 및 수리, 낡은 주방을 새것처럼 복원하는 전문 기술력을 갖추고 있습니다.",
        "싱크대 막힘은 심각한 악취로 이어집니다.",
        "싱크대 문제는 배관에서 악취로 이어집니다. 확실하게 해결해 드립니다.",
        "설거지할 때 쓰는 기름이 배관 안에서 굳으면 싱크대 막힘의 주원인이 됩니다.",
        "싱크대 물이 천천히 빠진다면 배수 호스 안쪽에 음식물 찌꺼기가 쌓인 상태일 수 있습니다.",
        "싱크대 배수구 거름망과 배수 호스 교체로 냄새와 막힘을 함께 줄일 수 있습니다.",
        "음식물 분쇄기를 사용하는 싱크대는 배관에 찌꺼기가 쌓이기 쉬워 주기적 점검이 필요합니다.",
        "싱크대 하부장 바닥이 부풀었다면 오랫동안 물이 샌 흔적일 수 있습니다.",
        "싱크대 배수구와 상판 사이 실리콘을 새로 시공해 틈새 누수를 막아드립니다.",
        "싱크대 물을 내렸더니 옆집이나 베란다에서 물이 올라온다면 공용 배관 점검이 필요합니다.",
        "싱크대 배수 트랩을 교체하면 하수구 냄새가 주방으로 올라오는 것을 줄일 수 있습니다.",
        "아파트 저층 세대는 싱크대 역류가 자주 생길 수 있어 배관 세척이 도움이 됩니다.",
        "싱크대 수전 교체와 배수구 교체를 함께 진행하면 출동 비용을 한 번에 아낄 수 있습니다.",
        "싱크대 하부 배관이 흔들리거나 처져 있다면 연결부가 빠지기 전에 보강해야 합니다.",
        "싱크대 배수구 뚜껑과 거름망이 맞지 않는다면 규격에 맞는 제품으로 교체해 드립니다.",
        "뜨거운 물만 부어서는 싱크대 기름 막힘이 근본적으로 해결되지 않습니다.",
        "싱크대 막힘 작업 시 하부장 물건을 보호하고 작업 후 깔끔하게 정리해 드립니다.",
        "식당과 카페의 업소용 싱크대 막힘도 영업에 지장 없도록 빠르게 처리합니다.",
        "싱크대 배관 내시경 점검으로 막힌 위치를 정확히 찾아 필요한 구간만 작업합니다.",
        "싱크대 배수구에서 하수 냄새가 난다면 트랩 안에 고인 물이 말랐는지 확인해 보세요.",
        "싱크대 하부장에 습기가 차고 곰팡이가 핀다면 미세 누수를 의심해 봐야 합니다.",
        "커피 찌꺼기와 밥알도 싱크대 배관 안에 쌓이면 단단하게 굳어 막힘을 일으킵니다.",
        "싱크대 막힘이 반복된다면 배관 기울기 불량 여부까지 점검해 드립니다."
    ],
    "하수구": [
        "하수구 막힘의 주원인인 기름 슬러지와 머리카락을 고압 세척으로 말끔히 제거합니다.",
        "악취가 올라오는 하수구, 전용 트랩과 밀폐 시공으로 완벽하게 차단해 드립니다.",
        "오래된 하수구 배관의 노후 상태를 정밀 점검하고, 필요 시 부분 교체로 배수를 원활하게 합니다.",
        "화장실 및 베란다 하수구 역류 방지 장치 설치, 이제 물 넘침 걱정 없이 사용하세요.",
        "반복되는 하수구 막힘, 내시경 카메라를 통해 원인을 정확히 파악하고 근본적인 해결책을 제시합니다.",
        "막힌 하수구 신속하게 해결 해드립니다.",
        "욕실 바닥 하수구에 물이 고인다면 배수구 아래 머리카락 뭉치가 원인인 경우가 많습니다.",
        "베란다 하수구는 세탁기 배수와 빗물이 함께 흘러 막히기 쉬운 곳입니다.",
        "하수구 냄새가 밤에 더 심해진다면 트랩 봉수가 말라 냄새가 그대로 올라오는 상태일 수 있습니다.",
        "하수구 날파리가 계속 생긴다면 배수구 안쪽 오염물 청소와 트랩 교체가 필요합니다.",
        "하수구 뚜껑을 열기 어려운 구조도 전용 공구로 손상 없이 분리해 작업합니다.",
        "외부 맨홀과 연결된 하수구 막힘도 장비를 이용해 깊은 구간까지 뚫어드립니다.",
        "비가 많이 오는 날 하수구가 역류한다면 우수관과 오수관 연결 상태를 점검해야 합니다.",
        "하수구 막힘을 오래 방치하면 바닥 방수층이 손상돼 누수로 이어질 수 있습니다.",
        "상가 주방 하수구는 기름과 음식물이 쌓이기 쉬워 정기적인 고압 세척을 권해드립니다.",
        "하수구 배수구 커버를 냄새 차단형으로 교체하면 생활 악취를 크게 줄일 수 있습니다.",
        "하수구 막힘 작업 후 물을 충분히 흘려 배수가 시원하게 되는지 확인해 드립니다.",
        "주차장, 마당, 옥상 하수구 막힘도 출동해 처리해 드립니다.",
        "하수구에서 꾸르륵 소리가 나며 물이 올라온다면 배관 안쪽이 거의 막힌 상태입니다.",
        "하수구 막힘에 강한 약품을 반복해서 쓰면 배관이 상할 수 있어 주의가 필요합니다.",
        "하수구 배관 안쪽을 내시경으로 촬영해 막힘 원인을 사진으로 확인시켜 드립니다.",
        "오래된 주택 하수구는 배관 이음부가 벌어져 흙과 뿌리가 들어오는 경우도 있습니다.",
        "하수구 냄새 차단 트랩 설치는 짧은 시간에 끝나 생활 불편이 거의 없습니다.",
        "빌라 1층 하수구 역류는 건물 전체 배관과 연결돼 있어 정밀 점검이 필요합니다.",
        "하수구 청소와 함께 주변 실리콘과 줄눈 상태도 같이 확인해 드립니다."
    ],
    "화장실": [
        "화장실 전체 배수 불량 및 하수구 막힘, 전문 장비로 신속하게 해결해 드립니다.",
        "오래된 화장실 실리콘 재시공 및 줄눈 보수, 곰팡이 없는 쾌적한 공간으로 복원합니다.",
        "변기, 세면대, 수전 등 화장실 내 노후 부속품을 한 번에 점검하고 교체해 드립니다.",
        "화장실 타일 들뜸 및 파손 보수, 안전하고 깔끔하게 마무리해 드립니다.",
        "화장실에서 올라오는 원인 불명의 악취, 배관 및 환풍기 정밀 점검을 통해 원인을 뿌리 뽑습니다.",
        "화장실 악취, 집안 각종 악취로 이어집니다.",
        "모든 화장실 문제 빠르게 해결해드립니다.",
        "화장실 환풍기가 돌지 않거나 소음이 심하다면 모터 교체나 환풍기 교체가 필요합니다.",
        "화장실 천장에서 물이 떨어진다면 윗집 배관이나 방수층 문제일 수 있어 빠른 확인이 필요합니다.",
        "화장실 바닥 물빠짐이 나쁘면 바닥 구배 문제인지 배수구 막힘인지부터 확인합니다.",
        "화장실 줄눈이 검게 변했다면 줄눈 재시공으로 곰팡이와 물때를 한 번에 정리할 수 있습니다.",
        "욕조 배수구 막힘과 욕조 실리콘 보수도 함께 진행해 드립니다.",
        "화장실 문턱 아래로 물이 새어 나온다면 바닥 방수 상태 점검이 필요합니다.",
        "샤워부스 유리 실리콘이 떨어졌다면 물이 새기 전에 재시공하는 것이 좋습니다.",
        "화장실 수건걸이, 휴지걸이, 선반 등 욕실 액세서리 교체도 함께 가능합니다.",
        "화장실 리모델링 전에 배관 상태를 먼저 점검하면 공사 후 문제를 줄일 수 있습니다.",
        "아이와 어르신이 있는 집은 미끄럼 방지 시공과 안전 손잡이 설치를 함께 권해드립니다.",
        "화장실 배수구에서 냄새가 올라온다면 냄새 차단 트랩 설치만으로도 크게 개선됩니다.",
        "화장실 벽 타일 한 장이 깨졌다면 같은 규격 타일로 부분 교체가 가능합니다.",
        "화장실 곰팡이가 반복된다면 환기 상태와 실리콘 상태를 함께 점검해야 합니다.",
        "상가와 사무실 공용 화장실 막힘, 누수도 빠르게 출동해 처리합니다.",
        "화장실 작업 후 물을 직접 흘려보며 배수와 누수 여부를 최종 확인해 드립니다.",
        "오래된 화장실 문 손잡이와 경첩 교체도 함께 문의하실 수 있습니다.",
        "화장실 조명이 어둡다면 욕실 전용 방습 조명으로 교체해 드립니다.",
        "화장실 바닥 타일 들뜸은 아래쪽 누수 신호일 수 있어 그대로 두지 않는 것이 좋습니다.",
        "변기, 세면대, 샤워기 문제가 한꺼번에 있다면 한 번의 방문으로 모두 점검해 드립니다."
    ]
}


def seeded(*parts) -> random.Random:
    """페이지마다 고정된 난수: 빌드할 때마다 본문이 바뀌지 않게 합니다."""
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    return random.Random(int(digest[:16], 16))


def build_timestamp() -> str:
    return datetime.now(timezone(timedelta(hours=9))).replace(microsecond=0).isoformat()


def regions_file(site: str) -> Path:
    return ROOT / f"dong_baroddul_{site}.txt"


def read_regions(path: Path) -> list[str]:
    if not path.is_file():
        raise ValueError(f"지역 파일이 없습니다: {path} (한 줄에 하나씩 '서울특별시 마포구' 형식)")
    names = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name = unicodedata.normalize("NFC", " ".join(line.split()))
        if not name:
            continue
        if not re.fullmatch(r"[가-힣A-Za-z0-9 .·()-]+", name):
            raise ValueError(f"지역명에 사용할 수 없는 문자가 있습니다: {name}")
        if name not in names:
            names.append(name)
    if not names:
        raise ValueError(f"지역 파일이 비어 있습니다: {path}")
    return names


def short_region(name: str) -> str:
    """'경기도 고양시 일산동구' -> '고양시 일산동구', '서울특별시 마포구' -> '마포구'."""
    parts = name.split()
    return " ".join(parts[1:]) if len(parts) > 1 else name


def page_url(number: int, slug: str) -> str:
    # 영문·숫자만 쓰는 짧은 주소 (한글·공백 인코딩 문제 없음)
    return f"/area{number}/{slug}/"


def work_photos(site: str, region: str, service: dict, pool: list[str]) -> list[str]:
    matching = [p for p in service["photos"] if p in pool] or pool
    rng = seeded(site, region, service["slug"], "photos")
    chosen = rng.sample(matching, min(WORK_IMAGE_COUNT, len(matching)))
    return [f"/images/work/{name}" for name in chosen]


def service_page(site: str, number: int, region: str, service: dict, use_keywords: bool, pool: list[str]) -> dict:
    rng = seeded(site, region, service["slug"])
    area = short_region(region)
    headline = rng.choice(service["keyword_titles"] if use_keywords else service["titles"]).format(region=area)
    sentences = []
    for key in service["keys"]:
        sentences += SERVICE_DESCRIPTIONS[key]
    picked = rng.sample(sentences, min(9, len(sentences)))
    columns = [picked[0:3], picked[3:6], picked[6:9]]
    photos = work_photos(site, region, service, pool)
    description = f"{area} {service['name']} 상담. {service['intro']} {picked[0]}"
    return {
        "page_type": "service", "region": region, "area": area, "slug": service["slug"],
        "name": service["name"], "category": service["category"], "url": page_url(number, service["slug"]),
        "title": f"{headline} | {BRAND}", "headline": headline, "description": description,
        "intro": service["intro"], "columns": columns, "work_images": photos,
    }


def rss_body(page: dict) -> str:
    lines = [page["description"]]
    for column in page["columns"]:
        lines += column
    return "\n".join(lines)


def write_rss(path: Path, host: str, pages: list[dict]) -> None:
    base = f"https://{host}"
    atom = "http://www.w3.org/2005/Atom"
    ET.register_namespace("atom", atom)
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    for tag, value in (("title", f"{BRAND} 지역별 막힘·누수 상담"), ("link", base + "/"),
                       ("description", f"{BRAND} 변기·싱크대·세면대·하수구 막힘, 수전 교체 상담"), ("language", "ko")):
        ET.SubElement(channel, tag).text = value
    ET.SubElement(channel, f"{{{atom}}}link", {"href": base + "/index.xml", "rel": "self", "type": "application/rss+xml"})
    for page in pages:
        item = ET.SubElement(channel, "item")
        url = base + quote(page["url"], safe="/")
        ET.SubElement(item, "title").text = page["title"]
        ET.SubElement(item, "link").text = url
        ET.SubElement(item, "guid", {"isPermaLink": "true"}).text = url
        ET.SubElement(item, "description").text = rss_body(page)
        ET.SubElement(item, "category").text = page["category"]
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)


def write_json(path: Path, values: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare_source(source: Path, site: str, names: list[str]) -> None:
    host = f"{site}.{DOMAIN}"
    pool = sorted(p.name for p in (ROOT / "static" / "images" / "work").glob("*.jpg"))
    if not pool:
        raise RuntimeError("static/images/work 에 작업 사진(jpg)이 없습니다.")
    # 문의 폼 주소 선택: 이 사이트 출장 지역만
    address = {}
    for name in names:
        parts = name.split()
        cities = address.setdefault(parts[0], [])
        if len(parts) > 1 and parts[1] not in cities:
            cities.append(parts[1])

    layouts = source / "layouts"
    layouts.mkdir(parents=True)
    for name in ("single.html", "list.html"):
        shutil.copyfile(TEMPLATE, layouts / name)
    shutil.copyfile(HOME_TEMPLATE, layouts / "home.html")
    config = {
        "baseURL": f"https://{host}/", "locale": "ko-KR", "defaultContentLanguage": "ko", "title": BRAND,
        "disableKinds": ["taxonomy", "term", "RSS", "section"],
        "outputs": {"home": ["HTML"], "page": ["HTML"]},
        "params": {"brand": BRAND, "phone": PHONE, "tel": PHONE.replace("-", ""), "form": FORM,
                   "hero_image": HERO_IMAGE, "address_regions": address,
                   "services": [{"slug": s["slug"], "name": s["name"], "intro": s["intro"]} for s in SERVICES],
                   "areas": [short_region(n) for n in names]},
    }
    (source / "hugo.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

    content = source / "content"
    lastmod = build_timestamp()
    pages = []
    for service in SERVICES:
        # 키워드형 제목은 지역의 절반 정도만, 위치는 고정 난수로
        rng = seeded(site, service["slug"], "keywords")
        keyword_regions = set(rng.sample(range(len(names)), (len(names) * TITLE_KEYWORD_PERCENT + 99) // 100))
        for number, region in enumerate(names, 1):
            pages.append(service_page(site, number, region, service, number - 1 in keyword_regions, pool))
    for page in pages:
        number = int(page["url"].split("/")[1][4:])
        page["same_area"] = [{"name": f"{p['area']} {p['name']}", "url": p["url"]}
                             for p in pages if p["region"] == page["region"] and p["slug"] != page["slug"]]
        page["same_service"] = [{"name": f"{p['area']} {p['name']}", "url": p["url"]}
                                for p in pages if p["slug"] == page["slug"] and p["region"] != page["region"]]
        write_json(content / f"area{number}" / f"{page['slug']}.md", {**page, "lastmod": lastmod})
    area_list = ", ".join(short_region(n) for n in names)
    home = {
        "title": f"{BRAND} | {area_list} 변기·싱크대·세면대·하수구 막힘 상담", "lastmod": lastmod,
        "description": f"{BRAND}은 {area_list} 지역의 변기·싱크대·세면대·하수구 막힘과 수전 교체를 상담합니다.",
        "regions": [{"name": short_region(name),
                     "links": [{"name": s["name"], "url": page_url(i, s["slug"])} for s in SERVICES]}
                    for i, name in enumerate(names, 1)],
    }
    write_json(content / "_index.md", home)

    static = source / "static"
    used = {HERO_IMAGE.lstrip("/"), "js/tailwind.js"} | {f"images/work/{p}" for p in pool}
    for relative in sorted(used):
        target = static / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "static" / relative, target)
    (static / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    (static / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: https://{host}/sitemap.xml\n", encoding="utf-8")
    write_rss(static / "index.xml", host, pages)
    # 네이버/구글 소유확인 파일: 예전처럼 static/ 바로 아래 것 + static/baroddul/ 아래 것
    for folder in (ROOT / "static", ROOT / "static" / "baroddul"):
        if folder.is_dir():
            for file in folder.iterdir():
                if file.is_file() and re.fullmatch(r"(?:naver[a-f0-9]+|google[a-f0-9]+)\.html", file.name):
                    shutil.copyfile(file, static / file.name)


def build(site: str) -> Path:
    hugo = shutil.which("hugo")
    if not hugo:
        raise RuntimeError("Hugo 실행 파일이 없습니다.")
    for template in (TEMPLATE, HOME_TEMPLATE):
        if not template.is_file():
            raise RuntimeError(f"템플릿이 없습니다: {template}")
    output = ROOT / f"public_{site}_{DOMAIN}"
    if output.exists() and not (output / MARKER).is_file():
        # 예전 baroddul.py 출력 폴더(표시 파일 없음)만 이름 규칙으로 확인 후 교체
        if not output.is_dir() or output.is_symlink():
            raise RuntimeError(f"출력 경로를 확인하세요: {output}")
    names = read_regions(regions_file(site))
    with tempfile.TemporaryDirectory(prefix=f"baroddul-{site}-") as folder:
        source = Path(folder)
        prepare_source(source, site, names)
        result = source / "public"
        subprocess.run([hugo, "--source", str(source), "--destination", str(result), "--minify", "--panicOnWarning"], check=True)
        pages = [p for p in result.rglob("index.html")]
        expected = len(list((source / "content").rglob("*.md")))
        if len(pages) != expected:
            raise RuntimeError(f"페이지 수가 예상과 다릅니다: {len(pages)} / {expected}")
        if output.exists():
            shutil.rmtree(output)
        shutil.copytree(result, output)
        (output / MARKER).write_text("Generated by baroddul.py\n", encoding="utf-8")
        (output / ".assetsignore").write_text(f"{MARKER}\n.assetsignore\n", encoding="utf-8")
    print(f"✅ [{site}] 빌드 완료: {len(pages)}개 페이지 ({len(names)}개 지역) → {output.name}", flush=True)
    return output


def deploy(site: str, output: Path) -> None:
    wrangler = shutil.which("wrangler")
    if not wrangler:
        raise RuntimeError("Wrangler CLI를 찾지 못했습니다.")
    print(f"--- 🚀 [{site}] Pages 배포 시작 ---", flush=True)
    subprocess.run([wrangler, "pages", "deploy", str(output), f"--project-name={site}"], check=True, cwd=ROOT)
    print(f"✅ [{site}] 배포 성공: https://{site}.{DOMAIN}/", flush=True)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=f"{BRAND} ({DOMAIN}) 사이트 빌드·배포")
    parser.add_argument("--sites", nargs="+", choices=SITES, default=SITES)
    parser.add_argument("--no-deploy", action="store_true", help="빌드만 하고 배포하지 않음")
    args = parser.parse_args(argv)
    try:
        for site in args.sites:
            output = build(site)
            if not args.no_deploy:
                deploy(site, output)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"❌ 실패: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
