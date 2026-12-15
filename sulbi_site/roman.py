"""한글 지명을 주소용 영문 slug 로 바꿉니다 (국어의 로마자 표기법을 단순화: 음절 단위, 연음·동화 일부만 반영)."""
from __future__ import annotations

import re

INITIAL = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "", "j", "jj", "ch", "k", "t", "p", "h"]
VOWEL = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae", "oe", "yo", "u", "wo", "we", "wi",
         "yu", "eu", "ui", "i"]
FINAL = ["", "k", "k", "k", "n", "n", "n", "t", "l", "k", "m", "l", "l", "l", "p", "l", "m", "p", "p", "t", "t",
         "ng", "t", "t", "k", "t", "p", "t"]


def romanize(text: str) -> str:
    syl = [ord(ch) - 0xAC00 if "가" <= ch <= "힣" else ch for ch in text]
    out: list[str] = []
    for i, s in enumerate(syl):
        if isinstance(s, str):
            out.append(s)
            continue
        ini, vow, fin = s // 588, (s % 588) // 28, s % 28
        prev_fin = syl[i - 1] % 28 if i > 0 and isinstance(syl[i - 1], int) else None
        nxt_ini = syl[i + 1] // 588 if i + 1 < len(syl) and isinstance(syl[i + 1], int) else None
        onset = INITIAL[ini]
        if ini == 5:                                   # 초성 ㄹ
            if prev_fin in (4, 8):                     # ㄴㄹ·ㄹㄹ → ll (신림 sillim)
                onset = "l"
            elif prev_fin:                             # 그 밖의 받침 뒤 → n (종로 jongno)
                onset = "n"
            else:
                onset = "r"
        elif ini == 2 and prev_fin == 8:               # ㄹㄴ → ll (별내 byeollae)
            onset = "l"
        coda = FINAL[fin]
        if fin == 4 and nxt_ini == 5:                  # ㄴ받침 + ㄹ → l
            coda = "l"
        elif nxt_ini in (2, 5) and coda == "k":        # ㄱ받침 + ㄴ/ㄹ → ng (백련 baengnyeon)
            coda = "ng"
        elif nxt_ini in (2, 5) and coda == "p":        # ㅂ받침 + ㄴ/ㄹ → m (왕십리 wangsimni)
            coda = "m"
        out.append(onset + VOWEL[vow] + coda)
    return "".join(out)


def slugify(name: str) -> str:
    """'일산서구' → 'ilsanseo-gu', '야당동' → 'yadang-dong', '교하읍 동패리' → 'gyoha-eup-dongpae-ri'."""
    parts = []
    for word in name.split():
        ga = re.fullmatch(r"(.+?)동(\d+)가", word)
        if ga:
            parts.append(f"{romanize(ga.group(1))}-dong-{ga.group(2)}-ga")
            continue
        m = re.fullmatch(r"(.+?)(\d*)(동|구|시|군|읍|면|리|가)", word)
        if m and m.group(1):
            base, num, suffix = m.groups()
            parts.append(f"{romanize(base)}{num}-{romanize(suffix)}")
        else:
            parts.append(romanize(word))
    slug = "-".join(parts).lower()
    slug = re.sub(r"[^a-z0-9-]+", "-", slug)
    return re.sub(r"-{2,}", "-", slug).strip("-")
