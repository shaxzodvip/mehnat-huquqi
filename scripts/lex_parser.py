import json
import os
import re
import requests
from bs4 import BeautifulSoup

# lex.uz dagi lotin yozuvidagi rasmiy hujjat manzillari ("-" belgisi o'zbek lotinini bildiradi)
KODEKSLAR = [
    {"id": "konstitutsiya", "nomi": "Konstitutsiya", "url": "https://lex.uz/docs/-6445145"},
    {"id": "mk", "nomi": "Mehnat kodeksi", "url": "https://lex.uz/docs/-6257288"},
    {"id": "ok", "nomi": "Oila kodeksi", "url": "https://lex.uz/docs/-104720"},
    {"id": "mjtk", "nomi": "MJtK", "url": "https://lex.uz/docs/-97664"},
    {"id": "ipk", "nomi": "IPK", "url": "https://lex.uz/docs/-3523891"},
    {"id": "ijro", "nomi": "Ijro qonuni", "url": "https://lex.uz/docs/-26477"},
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
}

MODDA_REGEX = re.compile(r"^(\d+(?:[-¹²³⁴⁵⁶⁷⁸⁹⁰]+)?)-modda\.\s*(.*)$")

def tozalash(matn: str) -> str:
    matn = re.sub(r"\[(?:OKOZ|TSZ|ОКОЗ):.*?\]", "", matn, flags=re.DOTALL)
    matn = re.sub(r"\s+", " ", matn).strip()
    return matn

def kodeksni_olish(kodeks: dict) -> list:
    print(f"Yuklanmoqda: {kodeks['nomi']} ({kodeks['url']})")
    resp = requests.get(kodeks["url"], headers=HEADERS, timeout=60)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    # Keraksiz izoh va eski tahrir tugmalarini olib tashlash
    for tag in soup.select("script, style, .lx_link_old, .lx_comment"):
        tag.decompose()

    qatorlar = [tozalash(el.get_text(" ", strip=True)) for el in soup.find_all(["div", "p"]) if not el.find(["div", "p"])]
    qatorlar = [q for q in qatorlar if q and q not in ("Oldingi tahrirga qarang.", "Keyingi tahrirga qarang.")]

    moddalar = []
    joriy = None

    for q in qatorlar:
        m = MODDA_REGEX.match(q)
        if m:
            if joriy and joriy["matn"].strip():
                moddalar.append(joriy)
            raqam = m.group(1)
            sarlavha = m.group(2).strip() or f"{raqam}-modda"
            joriy = {
                "kodeks": kodeks["nomi"],
                "raqam": raqam,
                "sarlavha": sarlavha,
                "matn": ""
            }
        elif joriy is not None:
            # Bo'lim/bob sarlavhasiga yetganda matnni to'xtatish
            if re.match(r"^(?:[IVXLC]+\s+BO[ʻ'’]LIM|\d+-bob\.)", q, re.IGNORECASE):
                continue
            joriy["matn"] = (joriy["matn"] + "\n" + q).strip() if joriy["matn"] else q

    if joriy and joriy["matn"].strip():
        moddalar.append(joriy)

    print(f" -> {len(moddalar)} ta modda ajratib olindi.")
    return moddalar

def main():
    os.makedirs("kodekslar", exist_ok=True)
    indeks = []
    for k in KODEKSLAR:
        try:
            moddalar = kodeksni_olish(k)
            if moddalar:
                fayl_yoli = f"kodekslar/{k['id']}.json"
                with open(fayl_yoli, "w", encoding="utf-8") as f:
                    json.dump({"kodeks": k["nomi"], "url": k["url"], "moddalar": moddalar}, f, ensure_ascii=False)
                indeks.append({
                    "id": k["id"],
                    "nomi": k["nomi"],
                    "url": k["url"],
                    "soni": len(moddalar)
                })
        except Exception as e:
            print(f"Xatolik ({k['nomi']}): {e}")

    with open("kodekslar/indeks.json", "w", encoding="utf-8") as f:
        json.dump({"kodekslar": indeks}, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
