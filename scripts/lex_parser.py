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
BOB_REGEX = re.compile(
    r"^(?:[IVXLC]+|\d+)[\.\-\s]+(?:bob|bo[ʻ'’`]?lim)\b",
    re.IGNORECASE,
)
OKOZ_REGEX = re.compile(r"\b\d{2}\.\d{2}\.\d{2}\.\d{2}\b")

# lex.uz interfeysidagi ortiqcha tugma va izoh matnlari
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
    r"Oldingi tahrirga qarang\.?",
    r"Keyingi tahrirga qarang\.?",
    r"Олдинги таҳрирга қаранг\.?",
    r"Кейинги таҳрирга қаранг\.?",
    r"\[(?:OKOZ|TSZ|ОКОЗ):.*?\]",
]
CHIQINDI_REGEX = re.compile("|".join(CHIQINDI_IBORALAR), re.IGNORECASE | re.DOTALL)


def tozalash(matn: str) -> str:
    matn = CHIQINDI_REGEX.sub("", matn)
    matn = re.sub(r"\s+", " ", matn).strip()
    return matn


def kodeksni_olish(kodeks: dict) -> list:
    print(f"Yuklanmoqda: {kodeks['nomi']} ({kodeks['url']})")
    resp = requests.get(kodeks["url"], headers=HEADERS, timeout=60)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    # Faqat asosiy hujjat matni joylashgan qismni olish
    asosiy = soup.find(id="divCont") or soup

    # 1. Barcha yashirin tugmalar, izohlar, audio va menyu bloklarini o'chirish
    for tag in asosiy.select(
        "script, style, button, svg, input, select, "
        ".lx_link_old, .lx_comment, .act_tools, .doc_tools, "
        "[class*='tool'], [class*='audio'], [class*='suggest'], [class*='btn'], [class*='menu']"
    ):
        tag.decompose()

    # Ichida faqat lex.uz tugma yozuvi bor qolgan bloklarni ham o'chirish
    for el in list(asosiy.find_all(["div", "span", "a", "ul", "li"])):
        if el.attrs is None:
            continue
        t = el.get_text(" ", strip=True)
        if t and len(t) < 160 and not tozalash(t):
            el.decompose()

    # 2. Endi toza qolgan xatboshilarni ketma-ket yig'ish
    qatorlar = []
    for el in asosiy.find_all(["div", "p"]):
        if el.find(["div", "p"]):
            continue
        q = tozalash(el.get_text(" ", strip=True))
        if q and not OKOZ_REGEX.search(q):
    qatorlar.append(q)

    moddalar_dict = {}
    tartib = []
    joriy = None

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
        m = MODDA_REGEX.match(q)
        if m:
            saqlash(joriy)
            raqam = m.group(1)
            qoldiq = m.group(2).strip()
            # Agar modda sarlavhasiz bo'lib, darhol uzun gap boshlansa (masalan Konstitutsiyada)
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
            }
        elif joriy is not None:
            if BOB_REGEX.match(q):
                continue
            joriy["matn"] = (joriy["matn"] + "\n\n" + q).strip() if joriy["matn"] else q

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
