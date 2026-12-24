import html
import json
import re
from pathlib import Path
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent
KODEKSLAR_DIR = BASE_DIR / "kodekslar"
ROYXAT_PATH = KODEKSLAR_DIR / "royxat.json"
INDEKS_PATH = KODEKSLAR_DIR / "indeks.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; HuquqProParser/2.1; +https://www.huquq-pro.uz)"
    ),
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "uz-UZ,uz;q=0.9,ru;q=0.7,en;q=0.5",
}

# Qat'iy tozalash filtrlari
OKOZ_REGEX = re.compile(r"\b\d{2}\.\d{2}\.\d{2}\.\d{2}\b")
CHIQINDI_REGEX = re.compile(
    r"(?:"
    r"Ҳужжатга\s+таклиф\s+юбориш|"
    r"Аудиони\s+тинглаш|"
    r"Ҳужжат\s+элементидан\s+ҳавола\s+олиш|"
    r"Hujjatga\s+taklif\s+yubori[şs]h?|"
    r"Audioni\s+tingla[şs]h?|"
    r"Hujjat\s+elementidan\s+havola\s+oli[şs]h?|"
    r"Қонунчилик\s+маълумотлари\s+миллий\s+базаси|"
    r"LexUZ\s+sharhi"
    r")",
    re.IGNORECASE,
)
SHARH_BOSH_REGEX = re.compile(
    r"^\s*(?:LexUZ\s+sharhi|Қўшимча\s+маълумот|Qo['ʻ‘’`]?shimcha\s+ma['ʻ‘’`]?lumot|Шарҳ)\s*[:\-—]",
    re.IGNORECASE,
)
QARANG_REGEX = re.compile(
    r"(?:Oldingi|Keyingi)\s+tahrirga\s+qarang\.?|"
    r"(?:Олдинги|Кейинги)\s+таҳрирга\s+қаранг\.?",
    re.IGNORECASE,
)


def normalize_lex_url(raw_url: str) -> str:
    m = re.search(r"lex\.uz/(?:[a-z]{2}/)?docs/(-?)(\d+)", str(raw_url or ""), re.I)
    if not m:
        return str(raw_url or "").strip()
    return f"https://lex.uz/docs/-{m.group(2)}"


def remove_noise_tags(soup: BeautifulSoup) -> None:
    """button, script, style, svg va lex.uz tool/action elementlarini o'chiradi."""
    for tag in soup.find_all(["button", "script", "style", "svg", "noscript", "nav", "footer"]):
        tag.decompose()
    noise_cls = re.compile(
        r"(?:btn|button|tool|toolbar|action|share|audio|offer|suggest|comment|print|download|link-copy|act-tools|doc-tools)",
        re.IGNORECASE,
    )
    for el in soup.find_all(class_=noise_cls):
        # Faqat matni qisqa UI tugma/panellarni o'chiramiz (asosiy moddani kesib yubormaslik uchun)
        if len(el.get_text(" ", strip=True)) < 250 or CHIQINDI_REGEX.search(el.get_text(" ", strip=True)):
            el.decompose()


def clean_text(text: str) -> str:
    s = html.unescape(str(text or ""))
    s = CHIQINDI_REGEX.sub(" ", s)
    s = QARANG_REGEX.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def is_dirty_line(line: str) -> bool:
    if not line:
        return True
    if OKOZ_REGEX.search(line):
        return True
    if SHARH_BOSH_REGEX.search(line):
        return True
    return False


def has_ui_noise(raw: str) -> bool:
    return bool(CHIQINDI_REGEX.search(html.unescape(str(raw or ""))))


def clean_title(raw_title: str) -> str:
    s = clean_text(raw_title)
    s = re.sub(r"\s*[|—–-]\s*lex\.uz\b.*$", "", s, flags=re.I)
    s = re.sub(r"^lex\.uz\s*[|—–:-]\s*", "", s, flags=re.I)
    s = re.sub(r"^[\s|—–:,.;-]+|[\s|—–:,;]+$", "", s).strip()
    if s.startswith("«") and s.endswith("»") and len(s) > 2:
        s = s[1:-1].strip()
    return s


def is_placeholder_title(title: str) -> bool:
    t = str(title or "").strip()
    if len(t) < 3:
        return True
    if re.match(r"^lex\.?uz\s+hujjat(?:\s*#?\d+)?$", t, re.I):
        return True
    if re.match(r"^https?://", t, re.I):
        return True
    if has_ui_noise(t):
        return True
    return False


def is_generic_site_title(title: str) -> bool:
    low = title.lower().replace("'", "").replace("’", "")
    return (
        len(low) < 4
        or low in {"lex.uz", "lexuz", "lex uz"}
        or "qonunchilik malumotlari milliy bazasi" in low
        or "национальная база данных законодательства" in low
    )


def detect_category(title: str, existing_cat: str = "") -> str:
    valid = {"konstitutsiya", "kodeks", "qonun", "qaror", "boshqa"}
    c = str(existing_cat or "").strip().lower()
    if c in valid and not is_placeholder_title(title):
        return c
    low = title.lower()
    if "konstitutsiya" in low:
        return "konstitutsiya"
    if "kodeksi" in low or "kodeks" in low:
        return "kodeks"
    if "qarori" in low or "farmoni" in low or "qaror" in low or "farmon" in low:
        return "qaror"
    return c if c in valid else "qonun"


def extract_title(soup: BeautifulSoup, fallback: str) -> str:
    meta_candidates: List[str] = []
    heading_candidates: List[str] = []

    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        meta_candidates.append(str(og["content"]))

    if soup.title and soup.title.string:
        meta_candidates.append(soup.title.string)

    for cls in ("ACT_TITLE", "DOC_TITLE"):
        el = soup.find(class_=re.compile(cls, re.I))
        if el:
            heading_candidates.append(el.get_text(" ", strip=True))

    h1 = soup.find("h1")
    if h1:
        heading_candidates.append(h1.get_text(" ", strip=True))

    clean_headings = [r for r in heading_candidates if not has_ui_noise(r)]
    for raw in meta_candidates + clean_headings + heading_candidates:
        cleaned = clean_title(raw)
        if cleaned and not is_generic_site_title(cleaned):
            return cleaned[:220]

    return fallback

def deduplicate_articles(articles: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """raqam bo'yicha noyoblaydi: matni eng uzun (to'liq) nusxani saqlaydi."""
    unique: Dict[str, Dict[str, str]] = {}
    for idx, art in enumerate(articles):
        key = str(art.get("raqam") or "").strip() or f"__idx_{idx}"
        new_len = len(str(art.get("matn") or "").strip())
        if key not in unique:
            unique[key] = art
            continue
        old = unique[key]
        old_len = len(str(old.get("matn") or "").strip())
        if new_len > old_len:
            unique[key] = {
                **old,
                **art,
                "bolim": art.get("bolim") or old.get("bolim") or "",
                "bob": art.get("bob") or old.get("bob") or "",
                "paragraf": art.get("paragraf") or old.get("paragraf") or "",
            }
    return list(unique.values())


def parse_articles(soup: BeautifulSoup) -> List[Dict[str, str]]:
    articles: List[Dict[str, str]] = []
    current_bolim = ""
    current_bob = ""
    current_paragraf = ""
    current_art: Optional[Dict[str, str]] = None

    container = soup.find(id="divCont") or soup.body or soup
    for el in container.find_all(["div", "p", "h2", "h3", "h4"], recursive=True):
        classes = " ".join(el.get("class") or [])
        raw_txt = el.get_text(" ", strip=True)
        txt = clean_text(raw_txt)
        if not txt or is_dirty_line(txt):
            continue

        if "ACT_SECTION" in classes or re.match(r"^[IVXLCDM]+\s*BO['‘’`]?LIM\b", txt, re.I):
            current_bolim = txt
            continue
        if "ACT_CHAPTER" in classes or re.match(r"^\d+\s*-?\s*BOB\b", txt, re.I):
            current_bob = txt
            continue
        if "ACT_PARAGRAPH" in classes or txt.startswith("§"):
            current_paragraf = txt
            continue

        modda_m = re.match(r"^(\d+(?:-\d+)?)\s*-\s*modda\.?\s*(.*)$", txt, re.I)
        if "ACT_ARTICLE" in classes or modda_m:
            if current_art:
                articles.append(current_art)
            if modda_m:
                raqam = modda_m.group(1)
                sarlavha = clean_text(modda_m.group(2))
            else:
                raqam = str(len(articles) + 1)
                sarlavha = txt
            current_art = {
                "raqam": raqam,
                "sarlavha": sarlavha,
                "matn": "",
                "bolim": current_bolim,
                "bob": current_bob,
                "paragraf": current_paragraf,
            }
        elif current_art and ("ACT_TEXT" in classes or el.name in ("div", "p")):
            if len(el.find_all(["div", "p"])) == 0 and txt != current_art["sarlavha"]:
                if current_art["matn"]:
                    current_art["matn"] += "\n" + txt
                else:
                    current_art["matn"] = txt

    if current_art:
        articles.append(current_art)

    return deduplicate_articles(articles)


def load_royxat() -> List[Dict]:
    if not ROYXAT_PATH.exists():
        return []
    raw = json.loads(ROYXAT_PATH.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        return raw.get("hujjatlar") or raw.get("kodekslar") or []
    return []


def main() -> None:
    KODEKSLAR_DIR.mkdir(parents=True, exist_ok=True)
    royxat = load_royxat()
    if not royxat:
        print("kodekslar/royxat.json bo'sh yoki topilmadi.")
        return

    royxat_ozgardi = False
    indeks: List[Dict] = []

    for item in royxat:
        if not isinstance(item, dict):
            continue
        doc_id = str(item.get("id") or "").strip().replace(".json", "")
        raw_url = str(item.get("url") or item.get("lexUrl") or "").strip()
        if not doc_id or not raw_url:
            continue

        norm_url = normalize_lex_url(raw_url)
        existing_title = str(item.get("nomi") or "").strip()
        existing_cat = str(item.get("kategoriya") or "").strip()

        print(f"Yuklanmoqda: {doc_id} -> {norm_url}")
        moddalar: List[Dict[str, str]] = []
        title = clean_title(existing_title) if existing_title else doc_id.upper()

        try:
            resp = requests.get(norm_url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            # Avval toza sarlavhani meta/head bilan birga ajratib olamiz, so'ng UI tugmalarni o'chiramiz
            fetched_title = extract_title(soup, "")
            remove_noise_tags(soup)

            if fetched_title and is_placeholder_title(existing_title):
                title = fetched_title
                item["nomi"] = title
                royxat_ozgardi = True
            elif title != existing_title and has_ui_noise(existing_title):
                item["nomi"] = title
                royxat_ozgardi = True

            moddalar = parse_articles(soup)
            print(f"  OK: {title} ({len(moddalar)} modda)")
        except Exception as exc:
            print(f"  XATO ({doc_id}): {exc}")

        kategoriya = detect_category(title, existing_cat)
        if item.get("kategoriya") != kategoriya:
            item["kategoriya"] = kategoriya
            royxat_ozgardi = True
        if item.get("url") != norm_url:
            item["url"] = norm_url
            royxat_ozgardi = True

        doc_path = KODEKSLAR_DIR / f"{doc_id}.json"
        if moddalar:
            doc_payload = {
                "id": doc_id,
                "nomi": title,
                "url": norm_url,
                "kategoriya": kategoriya,
                "soni": len(moddalar),
                "moddalar": moddalar,
            }
            doc_path.write_text(
                json.dumps(doc_payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            soni = len(moddalar)
        elif doc_path.exists():
            try:
                old_doc = json.loads(doc_path.read_text(encoding="utf-8"))
                soni = int(old_doc.get("soni") or len(old_doc.get("moddalar") or []))
            except Exception:
                soni = 0
        else:
            soni = 0

        indeks.append(
            {
                "id": doc_id,
                "nomi": title,
                "url": norm_url,
                "kategoriya": kategoriya,
                "soni": soni,
            }
        )

    if royxat_ozgardi:
        ROYXAT_PATH.write_text(
            json.dumps(royxat, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    INDEKS_PATH.write_text(
        json.dumps(indeks, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Tayyor! {len(indeks)} ta hujjat kodekslar/indeks.json ga yozildi.")


if __name__ == "__main__":
    main()
