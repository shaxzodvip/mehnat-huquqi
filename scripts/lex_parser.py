import json
import os
import re
import requests
from bs4 import BeautifulSoup

KODEKSLAR = [
    {"id": "mk", "nomi": "Mehnat kodeksi", "url": "https://lex.uz/docs/-6257288"},
    {"id": "konstitutsiya", "nomi": "Konstitutsiya", "url": "https://lex.uz/docs/-6445145"},
    {"id": "ok", "nomi": "Oila kodeksi", "url": "https://lex.uz/docs/-104720"},
    {"id": "mjtk", "nomi": "MJtK", "url": "https://lex.uz/docs/-97664"},
    {"id": "ipk", "nomi": "IPK", "url": "https://lex.uz/docs/-3523891"},
    {"id": "ijro", "nomi": "Ijro qonuni", "url": "https://lex.uz/docs/-26477"},
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
}

MODDA_REGEX = re.compile(r"^(\d+(?:[-¹²³⁴⁵⁶⁷⁸⁹⁰\d]+)?)-modda\.\s*(.*)$")

BOLIM_REGEX = re.compile(
    r"^(?:(?:[IVXLC]+|\d+|BIRINCHI|IKKINCHI|UCHINCHI|TO[ʻ'’`]?RTINCHI|BESHINCHI|OLTINCHI|YETTINCHI|SAKKIZINCHI|TO[ʻ'’`]?QQIZINCHI|O[ʻ'’`]?NINCHI)[\.\-\s]+BO[ʻ'’`]?LIM\b.*|(?:UMUMIY|MAXSUS)\s+QISM\b.*)$",
    re.IGNORECASE,
)
BOB_REGEX = re.compile(
    r"^(?:[IVXLC]+|\d+(?:[-¹²³⁴⁵⁶⁷⁸⁹⁰\d]+)?)[\.\-\s]+BOB\b.*$",
    re.IGNORECASE,
)
PARAGRAF_REGEX = re.compile(
    r"^(?:§\s*\d+.*|\d+(?:[-¹²³⁴⁵⁶⁷⁸⁹⁰\d]+)?\s*[-–]?\s*(?:§|paragraf)\b.*)$",
    re.IGNORECASE,
)

OKOZ_REGEX = re.compile(r"\b\d{2}\.\d{2}\.\d{2}\.\d{2}\b")
SHARH_BOSH_REGEX = re.compile(r"^(?:lex\.?uz\s+sharhi|lex\.?uz\s+шарҳи|комментарий\s+lex\.?uz)$", re.IGNORECASE)
QARANG_REGEX = re.compile(r"^(?:qarang:|қаранг:|см\.?:|batafsil:)", re.IGNORECASE)

# Qavs ichidagi barcha tahrir/o'zgartirish/to'ldirish izohlarini olib tashlash
TAHRIR_IZOH_REGEX = re.compile(
    r"^\(.*(?:tahririda|to[ʻ'’`]?ldirilgan|chiqarib\s+tashlangan|o[ʻ'’`]?zgartirish|"
    r"qonunchilik\s+ma[ʻ'’`]?lumotlari\s+milliy\s+bazasi|qonun\s+hujjatlari\s+to[ʻ'’`]?plami|"
    r"axborotnomasi|o[ʻ'’`]?rq-\d+|kuchga\s+kirish\s+sanasi).*\)\.?$",
    re.IGNORECASE,
)

CHIQINDI_IBORALAR = [
    r"Ҳужжатга таклиф юбориш",
    r"Аудиони тинглаш",
    r"Ҳужжат элементидан ҳавола олиш",
    r"Hujjatga taklif yuborish",
    r"Audioni tinglash",
    r"Hujjat elementidan havola olish",
    r"Отправить предложение к документу",
    r"Прослушать аудио",
    r"Получить ссылку на элемент документа",
    r"Oldingi\s+tahrirga\s+qarang\.?",
    r"Keyingi\s+tahrirga\s+qarang\.?",
    r"Олдинги\s+таҳрирга\s+қаранг\.?",
    r"Кейинги\s+таҳрирга\s+қаранг\.?",
    r"\[(?:OKOZ|TSZ|ОКОЗ):.*?\]",
]
CHIQINDI_REGEX = re.compile("|".join(CHIQINDI_IBORALAR), re.IGNORECASE | re.DOTALL)


def tozalash(matn: str) -> str:
    # Avval barcha bo'sh joy va qator tashlashlarni bitta probelga keltiramiz
    matn = re.sub(r"\s+", " ", matn).strip()
    matn = CHIQINDI_REGEX.sub("", matn)
    matn = re.sub(r"\s+", " ", matn).strip()
    return matn


def kodeksni_olish(kodeks: dict) -> list:
    print(f"Yuklanmoqda: {kodeks['nomi']} ({kodeks['url']})")
    resp = requests.get(kodeks["url"], headers=HEADERS, timeout=60)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    asosiy = soup.find(id="divCont") or soup

    for tag in asosiy.select(
        "script, style, button, svg, input, select, "
        ".lx_link_old, .lx_comment, .lex_comment, .act_tools, .doc_tools, "
        "[class*='comment'], [class*='tool'], [class*='audio'], [class*='suggest'], [class*='btn'], [class*='menu']"
    ):
        tag.decompose()

    for el in list(asosiy.find_all(["div", "span", "a", "ul", "li"])):
        if el.attrs is None:
            continue
        t = el.get_text(" ", strip=True)
        if t and len(t) < 160 and not tozalash(t):
            el.decompose()

    qatorlar = []
    sharh_ichida = False

    for el in asosiy.find_all(["div", "p"]):
        if el.find(["div", "p"]):
            continue
        q = tozalash(el.get_text(" ", strip=True))
        if not q or OKOZ_REGEX.search(q):
            continue

        # Qavsli tahrir izohlarini tashlab ketish
        if TAHRIR_IZOH_REGEX.match(q):
            continue

        if SHARH_BOSH_REGEX.match(q):
            sharh_ichida = True
            continue
        if QARANG_REGEX.match(q):
            sharh_ichida = False
            continue
        if sharh_ichida:
            sharh_ichida = False
            if len(q) < 260 and not MODDA_REGEX.match(q):
                continue

        qatorlar.append(q)

    moddalar_dict = {}
    tartib = []
    joriy = None

    joriy_bolim = ""
    joriy_bob = ""
    joriy_paragraf = ""
    kutilayotgan_sarlavha = None

    def saqlash(m_obj):
        if not m_obj or not m_obj["matn"].strip():
            return
        r = m_obj["raqam"]
        if r not in moddalar_dict:
            moddalar_dict[r] = m_obj
            tartib.append(r)
        elif len(m_obj["matn"]) > len(moddalar_dict[r]["matn"]):
            moddalar_dict[r] = m_obj

    for q in qatorlar:
        if BOLIM_REGEX.match(q):
            saqlash(joriy)
            joriy = None
            joriy_bolim = q
            joriy_bob = ""
            joriy_paragraf = ""
            kutilayotgan_sarlavha = "bolim"
            continue

        if BOB_REGEX.match(q):
            saqlash(joriy)
            joriy = None
            joriy_bob = q
            joriy_paragraf = ""
            kutilayotgan_sarlavha = "bob"
            continue

        if PARAGRAF_REGEX.match(q):
            saqlash(joriy)
            joriy = None
            joriy_paragraf = q
            kutilayotgan_sarlavha = "paragraf"
            continue

        m = MODDA_REGEX.match(q)
        if m:
            saqlash(joriy)
            kutilayotgan_sarlavha = None
            raqam = m.group(1)
            qoldiq = m.group(2).strip()
            if len(qoldiq) > 150:
                sarlavha = f"{raqam}-modda"
                bosh_matn = qoldiq
            else:
                sarlavha = qoldiq or f"{raqam}-modda"
                bosh_matn = ""
            joriy = {
                "kodeks": kodeks["nomi"],
                "raqam": raqam,
                "sarlavha": sarlavha,
                "matn": bosh_matn,
                "bolim": joriy_bolim,
                "bob": joriy_bob,
                "paragraf": joriy_paragraf,
            }
        elif joriy is not None:
            joriy["matn"] = (joriy["matn"] + "\n\n" + q).strip() if joriy["matn"] else q
        elif kutilayotgan_sarlavha and len(q) < 180:
            if kutilayotgan_sarlavha == "bolim":
                joriy_bolim = f"{joriy_bolim}. {q}"
            elif kutilayotgan_sarlavha == "bob":
                joriy_bob = f"{joriy_bob}. {q}"
            elif kutilayotgan_sarlavha == "paragraf":
                joriy_paragraf = f"{joriy_paragraf}. {q}"
            kutilayotgan_sarlavha = None

    saqlash(joriy)
    natija = [moddalar_dict[r] for r in tartib]
    print(f" -> {len(natija)} ta toza modda ajratib olindi.")
    return natija


def main():
    os.makedirs("kodekslar", exist_ok=True)
    indeks = []
    for k in KODEKSLAR:
        try:
            moddalar = kodeksni_olish(k)
            if moddalar:
                fayl_yoli = f"kodekslar/{k['id']}.json"
                with open(fayl_yoli, "w", encoding="utf-8") as f:
                    json.dump(
                        {"kodeks": k["nomi"], "url": k["url"], "moddalar": moddalar},
                        f,
                        ensure_ascii=False,
                    )
                indeks.append({
                    "id": k["id"],
                    "nomi": k["nomi"],
                    "url": k["url"],
                    "soni": len(moddalar),
                })
        except Exception as e:
            print(f"Xatolik ({k['nomi']}): {e}")

    with open("kodekslar/indeks.json", "w", encoding="utf-8") as f:
        json.dump({"kodekslar": indeks}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
