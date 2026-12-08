"""Build one godtoilet.com site. Run with --help for preview/deployment options."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import quote
import re
import random
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "layouts" / "_default" / "godtoilet.html"
HOME_TEMPLATE = ROOT / "layouts" / "_default" / "godtoilet_home.html"
OUTPUT = ROOT / "public_godtoilet"
MARKER = ".godtoilet-generated"
BRAND = "변기신"
PHONE = "0507-1326-6763"
KAKAO = "https://open.kakao.com/o/sHNNi3Fi"
FORM = "https://formspree.io/f/xykaagko"
SUBDOMAINS = ["bungie"]
HERO_IMAGE = "/images/ssak/1.jpg"
WORK_IMAGE_COUNT = 6
# Search guides treat forced keyword repetition as spam; keep keyword titles to a natural share.
TITLE_KEYWORD_PERCENT = 50
RSS_ITEM_LIMIT = 50

# Preserve the address choices from ssak.html independently of that template.
ADDRESS_REGIONS = {
    "서울특별시": [
        "강남구",
        "강동구",
        "강북구",
        "강서구",
        "관악구",
        "광진구",
        "구로구",
        "금천구",
        "노원구",
        "도봉구",
        "동대문구",
        "동작구",
        "마포구",
        "서대문구",
        "서초구",
        "성동구",
        "성북구",
        "송파구",
        "양천구",
        "영등포구",
        "용산구",
        "은평구",
        "종로구",
        "중구",
        "중랑구"
    ],
    "부산광역시": [
        "강서구",
        "금정구",
        "기장군",
        "남구",
        "동구",
        "동래구",
        "부산진구",
        "북구",
        "사상구",
        "사하구",
        "서구",
        "수영구",
        "연제구",
        "영도구",
        "중구",
        "해운대구"
    ],
    "인천광역시": [
        "강화군",
        "계양구",
        "남구",
        "남동구",
        "동구",
        "부평구",
        "서구",
        "연수구",
        "옹진군",
        "중구"
    ],
    "대구광역시": [
        "중구",
        "동구",
        "서구",
        "남구",
        "북구",
        "수성구",
        "달서구",
        "달성군"
    ],
    "광주광역시": [
        "동구",
        "서구",
        "남구",
        "북구",
        "광산구"
    ],
    "대전광역시": [
        "동구",
        "중구",
        "서구",
        "유성구",
        "대덕구"
    ],
    "울산광역시": [
        "중구",
        "남구",
        "동구",
        "북구",
        "울주군"
    ],
    "경기도": [
        "가평군",
        "고양시",
        "과천시",
        "광명시",
        "광주시",
        "구리시",
        "군포시",
        "김포시",
        "남양주시",
        "동두천시",
        "부천시",
        "성남시",
        "수원시",
        "시흥시",
        "안산시",
        "안성시",
        "안양시",
        "양주시",
        "양평군",
        "여주시",
        "연천군",
        "오산시",
        "용인시",
        "의왕시",
        "의정부시",
        "이천시",
        "파주시",
        "평택시",
        "포천시",
        "하남시",
        "화성시"
    ],
    "강원도": [
        "원주시",
        "춘천시",
        "강릉시",
        "동해시",
        "속초시",
        "삼척시",
        "홍천군",
        "태백시",
        "철원군",
        "횡성군",
        "평창군",
        "영월군",
        "정선군",
        "인제군",
        "고성군",
        "양양군",
        "화천군",
        "양구군"
    ],
    "충청북도": [
        "청주시",
        "충주시",
        "제천시",
        "보은군",
        "옥천군",
        "영동군",
        "증평군",
        "진천군",
        "괴산군",
        "음성군",
        "단양군"
    ],
    "충청남도": [
        "천안시",
        "공주시",
        "보령시",
        "아산시",
        "서산시",
        "논산시",
        "계룡시",
        "당진시",
        "금산군",
        "부여군",
        "서천군",
        "청양군",
        "홍성군",
        "예산군",
        "태안군"
    ],
    "경상북도": [
        "포항시",
        "경주시",
        "김천시",
        "안동시",
        "구미시",
        "영주시",
        "영천시",
        "상주시",
        "문경시",
        "경산시",
        "군위군",
        "의성군",
        "청송군",
        "영양군",
        "영덕군",
        "청도군",
        "고령군",
        "성주군",
        "칠곡군",
        "예천군",
        "봉화군",
        "울진군",
        "울릉군"
    ],
    "경상남도": [
        "창원시",
        "김해시",
        "진주시",
        "양산시",
        "거제시",
        "통영시",
        "사천시",
        "밀양시",
        "함안군",
        "거창군",
        "창녕군",
        "고성군",
        "하동군",
        "합천군",
        "남해군",
        "함양군",
        "산청군",
        "의령군"
    ],
    "전라북도": [
        "전주시",
        "익산시",
        "군산시",
        "정읍시",
        "완주군",
        "김제시",
        "남원시",
        "고창군",
        "부안군",
        "임실군",
        "순창군",
        "진안군",
        "장수군",
        "무주군"
    ],
    "전라남도": [
        "여수시",
        "순천시",
        "목포시",
        "광양시",
        "나주시",
        "무안군",
        "해남군",
        "고흥군",
        "화순군",
        "영암군",
        "영광군",
        "완도군",
        "담양군",
        "장성군",
        "보성군",
        "신안군",
        "장흥군",
        "강진군",
        "함평군",
        "진도군",
        "곡성군",
        "구례군"
    ],
    "제주특별자치도": [
        "제주시",
        "서귀포시"
    ]
}

# Exactly four categories for each input region.
SERVICES = [{'slug': 'toilet-clog',
  'name': '변기 막힘',
  'tag': '배수 · 이물질',
  'title': '변기 물이 차오를 때, 막힌 원인부터 확인합니다',
  'description': '변기 물이 천천히 빠지거나 역류할 때 확인할 증상, 이물질 제거와 탈거 작업의 차이, 상담 전에 준비할 내용을 안내합니다.',
  'intro': '휴지로 인한 일시적인 막힘과 단단한 물건이 걸린 막힘은 처리 방법이 다릅니다. 물 내려가는 상태와 빠진 물건을 확인한 뒤 필요한 작업 범위를 상담하세요.',
  'symptoms': ['물을 내리면 수위가 높아졌다가 천천히 내려가요', '물티슈나 작은 물건이 들어간 뒤부터 막혔어요', '뚫어뻥을 사용해도 같은 증상이 반복돼요'],
  'steps': [{'title': '배수 상태 확인', 'text': '변기만 막혔는지, 욕실의 다른 배수구에도 문제가 있는지 확인해 작업 범위를 구분합니다.'},
            {'title': '이물질에 맞는 작업', 'text': '물건의 종류와 걸린 위치에 따라 제거 방법을 정합니다. 탈거가 필요한 경우 이유와 비용 범위를 먼저 확인하세요.'},
            {'title': '배수 테스트', 'text': '작업 뒤 물이 정상적으로 내려가는지, 바닥 연결부에서 물이 새지 않는지 함께 확인합니다.'}],
  'prepare': '넘칠 것 같다면 추가로 물을 내리지 마세요. 빠진 물건과 발생 시점, 변기 전체 사진을 보내주시면 상담에 도움이 됩니다.',
  'cost': '변기 탈거 여부, 이물질 위치, 공용 배관까지 점검해야 하는지에 따라 작업 범위가 달라집니다.',
  'faq': [{'q': '뚫어뻥을 계속 사용해도 될까요?', 'a': '단단한 물건이 들어갔거나 물이 넘칠 정도라면 반복 사용을 멈추고 물건의 종류를 먼저 알려주세요.'},
          {'q': '변기를 반드시 떼어내야 하나요?', 'a': '모든 막힘에 탈거가 필요한 것은 아닙니다. 이물질 위치와 접근 가능한 경로를 확인해 결정합니다.'}],
  'category': '변기'},
 {'slug': 'basin-drain',
  'name': '세면대 배수·수리',
  'tag': '팝업 · 트랩',
  'title': '세면대 물 빠짐과 아래쪽 누수, 부위별로 확인합니다',
  'description': '세면대 팝업 작동 불량, 머리카락 막힘, 트랩 누수의 차이와 부속 교체 상담에 필요한 정보를 안내합니다.',
  'intro': '세면대의 물마개인 팝업과 아래 배수 트랩은 각각 역할이 다릅니다. 물마개가 열리지 않는 문제와 배수관 막힘을 구분하면 필요한 부속을 확인하기 쉽습니다.',
  'symptoms': ['물마개가 눌린 상태에서 올라오지 않아요', '물이 천천히 빠지고 배수구에 이물질이 보여요', '세면대 아래 연결 부위에서 물방울이 떨어져요'],
  'steps': [{'title': '팝업 작동 점검', 'text': '물마개가 충분히 열리는지, 조작 부위가 움직이는지 확인합니다.'},
            {'title': '트랩·부속 점검', 'text': '배수 트랩의 이물질과 연결부 상태를 확인하고 필요한 청소 또는 교체 범위를 정합니다.'},
            {'title': '배수와 밀폐 확인', 'text': '세면대에 물을 흘려보내 배수가 원활하고 연결 부위가 마른 상태인지 확인합니다.'}],
  'prepare': '세면대 위쪽 물마개와 아래쪽 배수관 사진을 함께 준비하세요. 하부장이 있으면 문을 열어 연결 부위가 보이게 촬영해 주세요.',
  'cost': '팝업·트랩 규격, 교체 부속 수, 하부장 내부의 작업 공간에 따라 달라집니다.',
  'faq': [{'q': '팝업과 트랩을 같이 교체해야 하나요?', 'a': '둘은 다른 부품입니다. 각각의 상태와 연결 규격을 확인해 필요한 부분을 정합니다.'},
          {'q': '세면대가 흔들리는 것도 상담할 수 있나요?', 'a': '가능합니다. 벽면 고정부와 세면대 전체 사진을 준비하고 흔들리는 방향을 알려주세요.'}],
  'category': '세면대'},
 {'slug': 'faucet-repair',
  'name': '수전 교체·누수',
  'tag': '수도꼭지 · 연결부',
  'title': '잠가도 떨어지는 물, 수전과 연결 부위를 구분합니다',
  'description': '수전 물 떨어짐, 호스 누수, 손잡이 이상을 확인하고 설치 방식과 규격에 맞는 수전 교체를 상담하는 방법입니다.',
  'intro': '토수구에서 물이 떨어지는 것과 수전 아래 호스에서 새는 것은 점검 부위가 다릅니다. 제품의 설치 방식과 누수 위치를 확인한 뒤 부속 수리 또는 교체를 상담하세요.',
  'symptoms': ['수도꼭지를 잠가도 물이 한 방울씩 떨어져요', '손잡이가 뻑뻑하거나 온도 조절이 어려워요', '수전 아래 호스나 벽면 연결부에서 물이 새요'],
  'steps': [{'title': '누수 위치 확인', 'text': '토수구, 손잡이, 급수 호스와 벽면 연결부 중 어디에서 물이 나오는지 확인합니다.'},
            {'title': '규격과 설치 방식 확인', 'text': '벽붙이형인지 상판 설치형인지, 설치 구멍과 연결 간격이 맞는지 확인합니다.'},
            {'title': '온수·냉수 테스트', 'text': '교체 후 온수와 냉수 작동, 손잡이 움직임, 연결부 누수를 확인합니다.'}],
  'prepare': '수전 전체, 설치된 바닥 또는 벽면, 아래 연결 호스 사진을 준비하세요. 구매 예정 제품이 있다면 모델명도 함께 보내주세요.',
  'cost': '수전 제품 가격, 연결 부품의 상태, 기존 제품의 분리 난이도에 따라 달라집니다.',
  'faq': [{'q': '아무 수전이나 구매해도 맞나요?', 'a': '설치 방식과 연결 규격이 다르면 설치가 어려울 수 있습니다. 구매 전에 현장 사진과 제품 규격을 함께 확인하세요.'},
          {'q': '물줄기가 약하면 수전을 교체해야 하나요?', 'a': '토수구 필터, 급수 밸브, 공급 상태 등 원인이 다양하므로 수전 교체 여부는 점검 후 판단합니다.'}],
  'category': '수전'},
 {'slug': 'drain-clog',
  'name': '하수구·배수관',
  'tag': '역류 · 악취',
  'title': '바닥으로 올라오는 물, 배수 범위를 먼저 파악합니다',
  'description': '욕실·베란다 바닥 배수구의 역류와 악취를 구분하고, 개별 배수구와 공용 배관 점검 범위를 안내합니다.',
  'intro': '한 배수구만 느리게 빠지는 경우와 여러 곳에서 동시에 역류하는 경우는 점검 범위가 다릅니다. 물이 올라오는 위치와 발생 조건을 구체적으로 알려주세요.',
  'symptoms': ['샤워 후 바닥에 물이 오래 고여요', '세탁기를 돌릴 때 배수구에서 물이 올라와요', '여러 배수구에서 동시에 소리나 냄새가 나요'],
  'steps': [{'title': '역류 조건 확인', 'text': '어떤 설비를 사용할 때 증상이 생기는지 확인하고 개별 배수구와 연결 배관을 구분합니다.'},
            {'title': '접근 가능한 구간 점검', 'text': '배관 경로와 점검구를 확인합니다. 공용부가 관련되면 관리 주체와 작업 범위를 먼저 협의해야 합니다.'},
            {'title': '재현 조건으로 확인', 'text': '문제가 생기던 사용 조건에서 배수가 정상인지 확인하고 확인하지 못한 구간도 안내받으세요.'}],
  'prepare': '역류가 시작되는 상황을 짧은 영상으로 남겨 주세요. 다른 세대에도 같은 문제가 있는지 확인하면 공용 배관 문제를 구분하는 데 도움이 됩니다.',
  'cost': '배관 길이와 접근 위치, 점검 장비 필요 여부, 공용부 작업 포함 여부에 따라 달라집니다.',
  'faq': [{'q': '배수구 냄새만 나도 점검이 필요한가요?', 'a': '막힘 외에 트랩과 봉수 상태도 확인 대상입니다. 냄새가 나는 시간과 물 사용 여부를 알려주세요.'},
          {'q': '아파트 공용 배관도 바로 작업하나요?', 'a': '공용부는 관리사무소 등 관리 주체와 확인이 필요합니다. 먼저 증상 위치와 다른 세대의 상황을 전달해 주세요.'}],
  'category': '하수구'}]

# Category-specific observation guidance.
CHECKPOINTS = {'toilet-clog': [{'signal': '변기만 늦게 내려가요',
                  'check': '세면대와 바닥 배수구는 평소처럼 빠지는지 관찰해 주세요.',
                  'tell': '변기만의 증상인지 다른 배수구도 함께 느린지 알려주세요.'},
                 {'signal': '물건을 빠뜨렸어요',
                  'check': '물건의 재질과 크기, 마지막으로 보인 시점을 기억해 주세요.',
                  'tell': '칫솔·장난감처럼 형태가 있는 물건인지, 휴지류인지 구분해 주세요.'},
                 {'signal': '다른 곳에서도 물이 올라와요',
                  'check': '물을 더 흘려 재현하지 말고 이미 관찰한 위치를 기록해 주세요.',
                  'tell': '여러 배수구의 동시 증상이라면 연결 배관 점검도 상담해야 합니다.'}],
 'basin-drain': [{'signal': '물마개가 움직이지 않아요',
                  'check': '누르는 방식인지 뒤쪽 레버를 당기는 방식인지 확인해 주세요.',
                  'tell': '팝업 작동 문제와 물마개가 열린 상태의 배수 문제를 구분해 주세요.'},
                 {'signal': '아래 배수관이 새요',
                  'check': '수전을 사용할 때만 새는지, 물을 담아 둘 때도 새는지 관찰해 주세요.',
                  'tell': '세면대 바로 아래부터 벽·바닥 연결부까지 보이는 사진을 보내주세요.'}],
 'drain-clog': [{'signal': '세탁할 때만 역류해요',
                 'check': '세탁기 배수 호스가 연결된 위치와 물이 올라온 위치를 구분해 주세요.',
                 'tell': '특정 기기 사용과 연결된 증상이라는 점을 먼저 알려주세요.'},
                {'signal': '여러 공간에서 동시에 느리게 빠져요',
                 'check': '욕실·주방·베란다 중 증상이 있는 곳을 표시해 주세요.',
                 'tell': '공용부 여부는 현장 확인이 필요하므로 관리사무소 확인 내용도 전달해 주세요.'}],
 'faucet-repair': [{'signal': '출수구에서만 물이 떨어져요',
                    'check': '손잡이를 잠근 직후인지, 시간이 지나도 계속되는지 살펴봐 주세요.',
                    'tell': '제품 모델과 물이 떨어지는 주기를 알려주세요.'},
                   {'signal': '온수 또는 냉수 한쪽만 약해요',
                    'check': '다른 수전에서도 같은 쪽 물줄기가 약한지 비교해 주세요.',
                    'tell': '집 안 전체의 현상인지 특정 수전만의 현상인지 구분해 주세요.'}]}


# Each pool stays within its category; selection happens once per Python build.
CONTENT_VARIANTS = {
    "toilet-clog": {
        "titles": ["{region} 변기 막힘, 물이 차오를 때 확인할 점", "{region} 변기 막힘 상담과 배수 점검 안내", "{region} 변기 물 안 내려감, 이물질과 배관 점검", "{region} 변기 뚫음 상담 전 알아둘 작업 과정"],
        "intros": [
            "변기 물이 한 번에 내려가지 않는다면 수위 변화와 이물질 유입 여부를 함께 살펴야 합니다. 넘칠 우려가 있으면 추가로 물을 내리지 말고 이미 확인한 증상을 전달해 주세요.",
            "변기 막힘은 휴지 사용 뒤 시작되기도 하고 작은 물건을 빠뜨린 뒤 발생하기도 합니다. 증상이 생긴 계기와 다른 배수구 상태를 알려주시면 점검 범위를 상담하는 데 도움이 됩니다.",
            "물이 천천히 빠지는 변기와 전혀 내려가지 않는 변기는 현장에서 확인할 조건이 다를 수 있습니다. 배수 속도, 반복 여부, 이전에 시도한 조치를 함께 정리해 주세요."],
        "prepares": ["변기 전체 모습과 수위가 보이는 사진을 준비하고, 물건을 빠뜨렸다면 종류와 시점을 알려주세요.", "막힘이 시작된 시간과 뚫어뻥·세정제 사용 여부를 적어주세요. 물이 넘칠 듯하면 재현을 위해 다시 내리지 마세요.", "변기 주변 작업 공간과 다른 배수구의 상태를 확인해 주세요. 이물질을 억지로 밀어 넣거나 손을 깊이 넣지 마세요."],
        "costs": ["이물질 위치, 변기 탈거 필요 여부, 배관 접근 범위에 따라 작업 내용과 비용이 달라집니다.", "간단한 제거로 가능한지, 변기를 분리해 확인해야 하는지에 따라 비용을 상담합니다. 필요한 범위를 작업 전에 확인하세요.", "막힌 구간과 사용 장비, 탈거·재설치 포함 여부를 확인한 뒤 비용을 안내받으세요."],
    },
    "basin-drain": {
        "titles": ["{region} 세면대 막힘, 팝업과 배수관 확인 안내", "{region} 세면대 물 안 빠짐·트랩 누수 상담", "{region} 세면대 막힘과 배수 부속 수리 안내", "{region} 세면대 배수 불량, 증상별 점검과 상담"],
        "intros": [
            "세면대에 물이 고이면 먼저 물마개가 충분히 열리는지 확인해 주세요. 팝업이 움직이지 않는 문제와 아래 배수관의 막힘은 필요한 작업이 다를 수 있습니다.",
            "세면대 물 빠짐이 느리거나 아래쪽에 물방울이 맺힌다면 증상이 생기는 위치를 구분하는 것이 좋습니다. 위쪽 물마개와 아래 트랩 사진을 함께 준비해 주세요.",
            "세면대 배수에는 팝업과 트랩, 벽이나 바닥으로 이어지는 연결관이 관여합니다. 물이 고이는 현상과 연결부 누수가 함께 있는지도 상담할 때 알려주세요."],
        "prepares": ["팝업을 위에서 찍은 사진과 세면대 아래 배수관 사진을 준비해 주세요. 하부장 내부는 연결부가 보이도록 정리해 주세요.", "물마개가 눌리지 않는지, 열린 상태에서도 물이 고이는지 구분해 주세요. 사용한 배수 세정제가 있다면 함께 알려주세요.", "물이 처음 새는 연결 부위와 배수 속도를 알려주세요. 오래된 부속을 무리하게 돌리거나 분리하지 말고 상태를 촬영해 주세요."],
        "costs": ["팝업·트랩의 규격, 부속 교체 수량과 하부 작업 공간에 따라 비용이 달라집니다.", "배수관 청소로 가능한지, 부식된 부속을 교체해야 하는지 확인한 뒤 필요한 작업 비용을 상담합니다.", "세면대 아래 연결 방식과 기존 부품 상태, 교체 부속의 호환 여부를 확인해 작업 범위를 정합니다."],
    },
    "faucet-repair": {
        "titles": ["{region} 수전 교체·누수, 설치 규격부터 확인하세요", "{region} 수도꼭지 물샘과 수전 수리 상담", "{region} 수전 누수 점검과 교체 작업 안내", "{region} 수전 물 떨어짐, 연결부와 부속 상담"],
        "intros": [
            "수도꼭지를 잠가도 물이 떨어지는 증상과 아래 급수 호스에서 물이 새는 증상은 확인할 부위가 다릅니다. 처음 물이 보이는 위치와 제품 형태를 알려주세요.",
            "수전 교체를 생각하고 있다면 벽붙이형인지 상판 설치형인지 먼저 확인해 주세요. 설치 구멍과 연결 규격에 따라 사용할 제품이 달라질 수 있습니다.",
            "수전 손잡이가 뻑뻑하거나 온도 조절이 불편하다면 제품 상태와 급수 조건을 함께 살펴야 합니다. 냉수와 온수 중 어느 쪽에서 문제가 생기는지도 전달해 주세요."],
        "prepares": ["수전 전체와 벽·상판 연결 부위, 아래 급수 호스가 보이는 사진을 준비해 주세요. 구매할 제품이 있다면 모델명도 알려주세요.", "손잡이를 잠근 뒤에도 물이 떨어지는지와 누수 위치를 기록해 주세요. 설치된 수전의 제품 표시가 보이면 함께 촬영해 주세요.", "교체 제품 구매 여부와 온수·냉수 작동 상태를 알려주세요. 설치 공간이 보이도록 수전 주변 물건을 정리해 주세요."],
        "costs": ["수전 제품과 연결 부품의 종류, 기존 수전 분리 난이도에 따라 비용이 달라집니다.", "제품을 직접 준비하는지, 급수 호스나 연결 부속도 교체하는지에 따라 작업 범위를 상담합니다.", "설치 방식과 규격, 기존 연결부의 부식 상태를 확인한 뒤 교체 작업 비용을 안내받으세요."],
    },
    "drain-clog": {
        "titles": ["{region} 하수구 막힘·역류, 배수 구간 점검 안내", "{region} 하수구 물 안 빠짐과 배관 상담", "{region} 하수구 막힘, 욕실·베란다 배수 확인", "{region} 하수구 역류와 악취 증상별 상담"],
        "intros": [
            "욕실이나 베란다 하수구에서 물이 올라오면 어떤 설비를 사용했을 때 발생했는지 확인해 주세요. 한 곳의 막힘인지 여러 배수구의 공통 증상인지에 따라 점검 범위가 달라집니다.",
            "하수구에 물이 오래 고이거나 역류한다면 배수구 입구와 연결 배관을 나누어 살펴야 합니다. 물이 올라온 위치와 발생 조건을 상담할 때 알려주세요.",
            "하수구 냄새와 배수 지연이 항상 같은 원인으로 생기는 것은 아닙니다. 냄새가 나는 시간, 물 사용 여부, 다른 배수구의 상태를 함께 확인하면 상담에 도움이 됩니다."],
        "prepares": ["물이 올라온 위치와 직전에 사용한 설비를 알려주세요. 다른 세대에도 같은 증상이 있다면 관리사무소 확인 내용을 함께 전달해 주세요.", "욕실·베란다 중 증상이 있는 공간과 배수구 사진을 준비해 주세요. 역류를 재현하려고 추가로 물을 붓지 마세요.", "세탁기 사용 때만 발생하는지, 평소에도 느리게 빠지는지 구분해 주세요. 배관 점검구 위치를 알고 있다면 함께 알려주세요."],
        "costs": ["막힌 배관 구간, 점검구 접근성, 공용부 작업 필요 여부에 따라 비용이 달라집니다.", "개별 배수구 작업인지 연결 배관 점검까지 필요한지에 따라 장비와 작업 범위를 상담합니다.", "배관 경로와 작업 공간을 확인한 뒤 비용을 안내받으세요. 공용 배관은 관리 주체와의 협의가 필요할 수 있습니다."],
    },
}


KEYWORD_TITLES = {
    "toilet-clog": [
        "{region} 변기 막힘 업체, 배수 점검과 뚫음 상담",
        "{region} 변기 막힘 해결 업체 상담·작업 안내",
        "{region} 변기 막힘 점검 업체, 이물질 제거 상담",
        "{region} 변기 막힘 업체 상담 전 확인할 증상",
    ],
    "basin-drain": [
        "{region} 세면대 막힘 업체, 팝업·트랩 점검 상담",
        "{region} 세면대 막힘 수리 업체와 배수 부속 상담",
        "{region} 세면대 막힘 점검 업체, 물 빠짐과 누수 안내",
        "{region} 세면대 막힘 업체 상담·배수 작업 안내",
    ],
    "faucet-repair": [
        "{region} 수전 누수 점검 업체, 수리와 교체 상담",
        "{region} 수전 누수·물샘 수리 업체 상담",
        "{region} 수전 교체 업체, 설치 규격과 누수 점검 안내",
        "{region} 수도꼭지 누수·수전 교체 업체 상담",
    ],
    "drain-clog": [
        "{region} 하수구 막힘 업체, 역류와 배수 점검 상담",
        "{region} 하수구 막힘 점검 업체·배관 작업 안내",
        "{region} 하수구 막힘 업체 상담, 욕실·베란다 배수 확인",
        "{region} 하수구 막힘·역류 업체와 증상별 상담",
    ],
}


# The symptom word each category's keyword titles share ("막힘" does not describe faucets).
KEYWORD_TERMS = {"toilet-clog": "막힘", "basin-drain": "막힘", "faucet-repair": "누수", "drain-clog": "막힘"}
FAVICON_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><rect width="96" height="96" rx="22" fill="#1760e8"/>'
               '<text x="48" y="66" font-size="54" font-weight="900" text-anchor="middle" fill="#fff" '
               'font-family="system-ui,sans-serif">신</text></svg>\n')


def keyword_region_indexes(region_count: int, rng=None) -> set[int]:
    """Random placement with a rounded-up quota for each category, even in small builds."""
    rng = rng or random.SystemRandom()
    count = (region_count * TITLE_KEYWORD_PERCENT + 99) // 100
    return set(rng.sample(range(region_count), count))


def category_page(region: str, service: dict, rng=None, *, use_keywords: bool | None = None) -> dict:
    rng = rng or random.SystemRandom()
    variants = CONTENT_VARIANTS[service["slug"]]
    if use_keywords is None:
        use_keywords = rng.randrange(100) < TITLE_KEYWORD_PERCENT
    titles = KEYWORD_TITLES[service["slug"]] if use_keywords else variants["titles"]
    headline = rng.choice(titles).format(region=region)
    intro = f"{region} {service['category']} 상담 안내입니다. {rng.choice(variants['intros'])}"
    return {
        **service, "page_type": "service", "region": region,
        "url": region_url(region, service["slug"]),
        "title": f"{headline} | {BRAND}", "headline": headline,
        "description": intro, "intro": intro,
        "prepare": rng.choice(variants["prepares"]), "cost": rng.choice(variants["costs"]),
        "symptoms": rng.sample(service["symptoms"], len(service["symptoms"])),
        "checkpoints": rng.sample(CHECKPOINTS[service["slug"]], len(CHECKPOINTS[service["slug"]])),
        "faq": rng.sample(service["faq"], len(service["faq"])),
    }


def build_timestamp() -> str:
    """One shared modification time per build, used by sitemap lastmod."""
    return datetime.now(timezone(timedelta(hours=9))).replace(microsecond=0).isoformat()


def read_regions(path: Path) -> list[str]:
    """Read unique regions; every region produces four category pages."""
    if not path.is_file():
        raise ValueError(f"지역 파일이 없습니다: {path}")
    names = {unicodedata.normalize("NFC", " ".join(line.split()))
             for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()}
    for name in names:
        if not re.fullmatch(r"[가-힣A-Za-z0-9 .·()-]+", name) or not re.search(r"[가-힣A-Za-z0-9]", name):
            raise ValueError(f"지역명에 사용할 수 없는 문자가 있습니다: {name}")
    if not names:
        raise ValueError(f"지역 파일이 비어 있습니다: {path}")
    return sorted(names)


def default_regions_file() -> Path:
    return ROOT / ("dong.txt" if (ROOT / "dong.txt").is_file() else "dong2.txt")


def region_url(name: str, slug: str) -> str:
    # Keep Unicode here: Hugo encodes public URLs, not output directory names.
    return f"/areas/{name}/{slug}/"


def validate_domain(value: str) -> str:
    value = value.strip().lower().rstrip(".")
    if len(value) > 253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", value):
        raise argparse.ArgumentTypeError("도메인만 입력하세요. 예: godtoilet.com (https://, 경로 제외)")
    return value


def validate_subdomain(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", value):
        raise argparse.ArgumentTypeError("서브도메인 이름만 입력하세요. 예: bungie (점·공백·주소 제외)")
    return value


def pagination_links(domain: str, subdomains: list[str], chooser=None,
                     routes: list[tuple[str, str]] | None = None, current_path: str = "/") -> list[dict]:
    """Pick a configured host for each real page, once per build (not per visitor)."""
    choose = chooser or random.SystemRandom().choice
    if not routes:
        return []
    current = next(i for i, (path, _) in enumerate(routes) if path == current_path)
    visible = set(range(len(routes))) if len(routes) <= 9 else {0, len(routes) - 1, *range(max(0, current - 3), min(len(routes), current + 4))}
    return [{"number": number, "label": label, "path": path,
             "url": f"https://{choose(subdomains)}.{domain}{path}", "current": path == current_path}
            for number, (path, label) in enumerate(routes, 1) if number - 1 in visible]


def write_page(content: Path, filename: str, values: dict) -> None:
    target = content / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rss_body(page: dict) -> str:
    """Full visible text of a page for RSS, as Naver asks for whole bodies rather than summaries."""
    parts = [page["intro"], "증상: " + " / ".join(page["symptoms"]),
             *(f"{step['title']}: {step['text']}" for step in page["steps"]),
             "상담 전 준비: " + page["prepare"], "비용 안내: " + page["cost"],
             *(f"Q. {item['q']} A. {item['a']}" for item in page["faq"])]
    return "\n".join(parts)


def write_rss(path: Path, canonical_host: str, pages: list[dict]) -> None:
    """Publish RSS independently of Hugo's disabled home HTML and default RSS output."""
    base_url = f"https://{canonical_host}/"
    atom = "http://www.w3.org/2005/Atom"
    ET.register_namespace("atom", atom)
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    for tag, value in (("title", f"{BRAND} 지역별 설비 상담"), ("link", base_url),
                       ("description", "지역별 변기·세면대·수전·하수구 상담 안내"), ("language", "ko")):
        ET.SubElement(channel, tag).text = value
    ET.SubElement(channel, f"{{{atom}}}link", {"href": base_url + "index.xml", "rel": "self", "type": "application/rss+xml"})
    # RSS is a small feed; sitemap.xml remains the complete URL inventory.
    for page in pages[:RSS_ITEM_LIMIT]:
        item = ET.SubElement(channel, "item")
        url = base_url.rstrip("/") + quote(page["url"], safe="/")
        ET.SubElement(item, "title").text = page["title"]
        ET.SubElement(item, "link").text = url
        ET.SubElement(item, "guid", {"isPermaLink": "true"}).text = url
        ET.SubElement(item, "description").text = page.get("rss_body") or page["description"]
        ET.SubElement(item, "category").text = page["category"]
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)


def prepare_source(source: Path, domain: str, regions: Path, subdomains: list[str] | None = None) -> None:
    subdomains = list(dict.fromkeys(validate_subdomain(name) for name in (subdomains or SUBDOMAINS)))
    canonical_host = validate_domain(f"{subdomains[0]}.{domain}")
    names = read_regions(regions)
    address_regions = {province: list(cities) for province, cities in ADDRESS_REGIONS.items()}
    for name in names:
        parts = name.split()
        cities = address_regions.setdefault(parts[0], [])
        if len(parts) > 1 and parts[1] not in cities:
            cities.append(parts[1])
    routes = [(region_url(name, service["slug"]), f"{name} {service['category']}")
              for name in names for service in SERVICES]
    work_dir = ROOT / "static" / "images" / "work"
    work_images = sorted(path for path in work_dir.glob("*")
                         if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
    selected_assets = {HERO_IMAGE}
    # Keep the whole gallery pool available: cached pages may reference a previous build's selection.
    selected_assets.update(f"/images/work/{path.name}" for path in work_images)
    layouts = source / "layouts"
    layouts.mkdir()
    # Standalone template: no inheritance from the other brands' baseof.html.
    for name in ("single.html", "list.html"):
        shutil.copyfile(TEMPLATE, layouts / name)
    # The home page shares the content pages' stylesheet but has its own markup.
    style = re.search(r"<style>.*?</style>", TEMPLATE.read_text(encoding="utf-8"), re.S).group(0)
    (layouts / "home.html").write_text(HOME_TEMPLATE.read_text(encoding="utf-8").replace("{{/* STYLE */}}", style), encoding="utf-8")
    config = {
        "baseURL": f"https://{canonical_host}/", "locale": "ko-KR", "defaultContentLanguage": "ko", "title": BRAND,
        "disableKinds": ["taxonomy", "term", "RSS", "section"],
        "outputs": {"home": ["HTML"], "page": ["HTML"]},
        "params": {"brand": BRAND, "phone": PHONE, "tel": PHONE.replace("-", ""), "kakao": KAKAO,
                   "form": FORM, "address_regions": address_regions, "services": SERVICES, "hero_image": HERO_IMAGE,
                   "start_url": "/", "region_count": len(names)},
    }
    (source / "hugo.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    content = source / "content"
    feed_pages = []
    lastmod = build_timestamp()

    def publish(filename: str, values: dict) -> None:
        feed_pages.append(values)
        address_parts = values.get("region", "").split(maxsplit=2)
        values = {**values, "address_sido": address_parts[0] if address_parts else "",
                  "address_sigungu": address_parts[1] if len(address_parts) > 1 else "",
                  "address_detail": address_parts[2] if len(address_parts) > 2 else ""}
        selected = random.SystemRandom().sample(work_images, min(WORK_IMAGE_COUNT, len(work_images)))
        photos = [f"/images/work/{path.name}" for path in selected]
        selected_assets.update(photos)
        write_page(content, filename, {**values, "lastmod": lastmod, "pagination": pagination_links(domain, subdomains, routes=routes, current_path=values.get("url", "/")),
                                     "page_count": len(routes), "work_images": photos})

    keyword_regions = {service["slug"]: keyword_region_indexes(len(names)) for service in SERVICES}
    for number, region in enumerate(names):
        for service in SERVICES:
            values = category_page(region, service, use_keywords=number in keyword_regions[service["slug"]])
            values["rss_body"] = rss_body(values)
            values["related_services"] = [
                {"name": other["name"], "url": region_url(region, other["slug"])}
                for other in SERVICES if other["slug"] != service["slug"]
            ]
            publish(f"regions/area-{number}-{service['slug']}.md", values)
    # Real home page: brand title plus links to every region and category page.
    home = {"title": f"{BRAND} | 변기·세면대·수전·하수구 막힘·누수 설비 상담", "lastmod": lastmod,
            "description": f"{BRAND}은 " + ", ".join(dict.fromkeys(n.split()[1] if len(n.split()) > 1 else n for n in names))
                           + " 지역의 변기 막힘, 세면대 배수, 수전 누수·교체, 하수구 막힘을 상담합니다.",
            "regions": [{"name": name, "links": [{"name": service["name"], "url": region_url(name, service["slug"])} for service in SERVICES]}
                        for name in names]}
    content.mkdir(parents=True, exist_ok=True)
    (content / "_index.md").write_text(json.dumps(home, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    static = source / "static"
    for asset in sorted(selected_assets):
        relative = asset.lstrip("/")
        target = static / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "static" / relative, target)
    (static / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    (static / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: https://{canonical_host}/sitemap.xml\n", encoding="utf-8")
    write_rss(static / "index.xml", canonical_host, feed_pages)
    # Optional site-verification files must be explicitly placed here for this domain.
    extra = ROOT / "static" / "godtoilet"
    if extra.is_dir():
        for file in extra.iterdir():
            if file.is_file() and re.fullmatch(r"(?:naver[a-f0-9]+\.html|google[a-f0-9]+\.html)", file.name):
                shutil.copyfile(file, static / file.name)


def build(domain: str, regions: Path, subdomains: list[str] | None = None) -> Path:
    subdomains = subdomains or SUBDOMAINS
    hugo = shutil.which("hugo")
    if not hugo:
        raise RuntimeError("Hugo 실행 파일이 없습니다. Hugo 설치 후 다시 실행하세요.")
    for template in (TEMPLATE, HOME_TEMPLATE):
        if not template.is_file():
            raise RuntimeError(f"템플릿이 없습니다: {template}")
    # Only replace this exact, owned build directory; never accept an arbitrary delete path.
    if OUTPUT.is_symlink() or OUTPUT.resolve().parent != ROOT.resolve():
        raise RuntimeError("출력 경로가 프로젝트 내부의 전용 폴더가 아닙니다.")
    if OUTPUT.exists() and not (OUTPUT / MARKER).is_file():
        raise RuntimeError(f"기존 폴더를 보호하기 위해 중단했습니다: {OUTPUT} (소유 표시 없음)")
    with tempfile.TemporaryDirectory(prefix="godtoilet-") as folder:
        source = Path(folder)
        prepare_source(source, domain, regions, subdomains)
        result = source / "public"
        subprocess.run([hugo, "--source", str(source), "--destination", str(result),
                        "--minify", "--panicOnWarning"], check=True)
        html_files = list(result.rglob("*.html"))
        pages = [p for p in html_files if p.name == "index.html"]
        expected = len(list((source / "content").rglob("*.md")))  # includes _index.md (home)
        if len(pages) != expected:
            raise RuntimeError(f"페이지 수가 예상과 다릅니다: {len(pages)}")
        if OUTPUT.exists():
            shutil.rmtree(OUTPUT)
        shutil.copytree(result, OUTPUT)
        (OUTPUT / MARKER).write_text("Generated by godtoilet.py\n", encoding="utf-8")
        (OUTPUT / ".assetsignore").write_text(f"{MARKER}\n.assetsignore\n", encoding="utf-8")
    print(f"로컬 Hugo 빌드 완료: {len(pages)}개 페이지 → {OUTPUT}\n설정된 운영 주소: https://{subdomains[0]}.{domain}/", flush=True)
    return OUTPUT


class PreviewHandler(SimpleHTTPRequestHandler):
    """Static preview of the generated output (the home page is a real index.html)."""


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="변기신 서브도메인 사이트 생성 (기본: bungie.godtoilet.com 로컬 빌드)")
    parser.add_argument("--domain", type=validate_domain, default="godtoilet.com")
    parser.add_argument("--subdomains", nargs="+", type=validate_subdomain, default=SUBDOMAINS,
                        help="페이지네이션에 사용할 서브도메인 목록. 첫 항목이 대표 주소 (기본: bungie)")
    parser.add_argument("--regions-file", type=Path, default=default_regions_file(), help="지역 목록. dong_<첫 서브도메인>.txt가 있으면 그 파일, 없으면 dong.txt, 그것도 없으면 dong2.txt. 지역당 4개 카테고리 페이지 생성.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--serve", action="store_true", help="빌드 후 로컬 미리보기 서버 시작")
    mode.add_argument("--deploy", action="store_true", help="빌드 후 Cloudflare Pages에 실제 배포")
    parser.add_argument("--port", type=int, default=1313)
    parser.add_argument("--project-name", help="Cloudflare Pages 프로젝트명 (생략 시 첫 서브도메인, 기본: bungie)")
    args = parser.parse_args(argv)
    args.subdomains = list(dict.fromkeys(args.subdomains))
    # Each site gets its own areas: dong_<first subdomain>.txt wins when --regions-file is not given.
    site_regions = ROOT / f"dong_{args.subdomains[0]}.txt"
    if "--regions-file" not in (argv if argv is not None else sys.argv[1:]) and site_regions.is_file():
        args.regions_file = site_regions
    args.project_name = args.project_name or args.subdomains[0]
    for name in args.subdomains:
        try:
            validate_domain(f"{name}.{args.domain}")
        except argparse.ArgumentTypeError as error:
            parser.error(str(error))
    if not 1 <= args.port <= 65535:
        parser.error("포트는 1~65535 범위여야 합니다.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,57}[a-z0-9]|[a-z0-9]", args.project_name):
        parser.error("프로젝트명에는 소문자, 숫자, 하이픈만 사용할 수 있습니다.")
    try:
        output = build(args.domain, args.regions_file.resolve(), args.subdomains)
        if args.serve:
            handler = partial(PreviewHandler, directory=str(output))
            with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
                print(f"미리보기: http://127.0.0.1:{args.port}/ (종료: Ctrl+C)", flush=True)
                server.serve_forever()
        elif args.deploy:
            wrangler = shutil.which("wrangler")
            if not wrangler:
                raise RuntimeError("Wrangler CLI를 찾지 못했습니다. 설치 및 로그인을 확인하세요.")
            print(f"Cloudflare Pages 업로드 시작: 프로젝트 '{args.project_name}'", flush=True)
            subprocess.run([wrangler, "pages", "deploy", str(output),
                            "--project-name", args.project_name], check=True, cwd=ROOT)
            print("배포 완료. Pages 사용자 지정 도메인 연결 확인: " + ", ".join(f"{name}.{args.domain}" for name in args.subdomains))
        else:
            print("Cloudflare에는 아직 업로드하지 않았습니다. 배포하려면 다음 명령을 실행하세요:", flush=True)
            print(f"python godtoilet.py --domain {args.domain} --subdomains {' '.join(args.subdomains)} --deploy --project-name {args.project_name}", flush=True)
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"실패: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
