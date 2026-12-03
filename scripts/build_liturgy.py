import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
import requests
from bs4 import BeautifulSoup

BASE_OUTPUT_DIR = Path("docs/v1")

# Pemetaan singkatan umum ke singkatan baku LBI Indonesia (73 kitab)
LBI_BOOK_NORMALIZER = {
    "Kej": "Kej", "Kel": "Kel", "Im": "Im", "Bil": "Bil", "Ul": "Ul",
    "Yos": "Yos", "Hak": "Hak", "Rut": "Rut",
    "1Sam": "1Sam", "1 Sam": "1Sam", "2Sam": "2Sam", "2 Sam": "2Sam",
    "1Raj": "1Raj", "1 Raj": "1Raj", "2Raj": "2Raj", "2 Raj": "2Raj",
    "1Taw": "1Taw", "1 Taw": "1Taw", "2Taw": "2Taw", "2 Taw": "2Taw",
    "Ezr": "Ezr", "Neh": "Neh",
    "Tob": "Tob", "Ydt": "Ydt", "Est": "Est",
    "1Mak": "1Mak", "1 Mak": "1Mak", "2Mak": "2Mak", "2 Mak": "2Mak",
    "Ayb": "Ayb", "Mzm": "Mzm", "Ams": "Ams", "Pkh": "Pkh", "Kid": "Kid",
    "Keb": "Keb", "Sir": "Sir",
    "Yes": "Yes", "Yer": "Yer", "Rat": "Rat", "Bar": "Bar", "Yeh": "Yeh", "Dan": "Dan",
    "Hos": "Hos", "Yl": "Yl", "Am": "Am", "Ob": "Ob", "Yun": "Yun",
    "Mi": "Mi", "Nah": "Nah", "Hab": "Hab", "Zef": "Zef", "Hag": "Hag", "Za": "Za", "Mal": "Mal",
    "Mat": "Mat", "Mrk": "Mrk", "Luk": "Luk", "Yoh": "Yoh", "Kis": "Kis", "Rm": "Rm",
    "1Kor": "1Kor", "1 Kor": "1Kor", "2Kor": "2Kor", "2 Kor": "2Kor",
    "Gal": "Gal", "Ef": "Ef", "Flp": "Flp", "Kol": "Kol",
    "1Tes": "1Tes", "1 Tes": "1Tes", "2Tes": "2Tes", "2 Tes": "2Tes",
    "1Tim": "1Tim", "1 Tim": "1Tim", "2Tim": "2Tim", "2 Tim": "2Tim",
    "Tit": "Tit", "Flm": "Flm", "Ibr": "Ibr", "Yak": "Yak",
    "1Ptr": "1Ptr", "1 Ptr": "1Ptr", "2Ptr": "2Ptr", "2 Ptr": "2Ptr",
    "1Yoh": "1Yoh", "1 Yoh": "1Yoh", "2Yoh": "2Yoh", "2 Yoh": "2Yoh", "3Yoh": "3Yoh", "3 Yoh": "3Yoh",
    "Yud": "Yud", "Why": "Why",
}


def normalize_reference(raw: str | None) -> str | None:
    if not raw:
        return None
    text = re.sub(r"\s+", " ", raw.strip()).rstrip(".;")
    if not text or text == "-":
        return None

    # Hilangkan titik setelah singkatan kitab (mis. "Yes. 40:1-5" -> "Yes 40:1-5")
    text = re.sub(r"^([1-3]?\s?[A-Za-z]+)\.\s*", r"\1 ", text)

    for alias, canonical in LBI_BOOK_NORMALIZER.items():
        if text.startswith(alias + " "):
            text = canonical + text[len(alias):]
            break
    return text


def detect_season(celebration: str, color: str) -> str:
    lower = celebration.lower()
    if "adven" in lower:
        return "Adven"
    if "natal" in lower or "penampakan tuhan" in lower or "pembaptisan tuhan" in lower:
        return "Natal"
    if "prapaskah" in lower or "rabu abu" in lower or "pekan suci" in lower or "palma" in lower:
        return "Prapaskah"
    if "paskah" in lower or "kenaikan" in lower or "pentakosta" in lower:
        return "Paskah"
    if color == "Ungu":
        return "Adven/Prapaskah"
    return "Masa Biasa"


def normalize_color(raw_color: str) -> str:
    c = raw_color.strip().lower()
    if "hijau" in c:
        return "Hijau"
    if "putih" in c or "emas" in c:
        return "Putih"
    if "merah muda" in c or "pink" in c:
        return "Merah Muda"
    if "merah" in c:
        return "Merah"
    if "ungu" in c:
        return "Ungu"
    return "Hijau"


def fetch_month_schedule(year: int, month: int) -> dict[str, dict]:
    url = f"https://www.imankatolik.or.id/kalender.php?b={month}&t={year}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    }
    resp = requests.get(url, headers=headers, timeout=25)
    resp.raise_for_status()

    # Gunakan encoding yang terdeteksi jika iso-8859-1 / tidak jelas
    if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
        resp.encoding = resp.apparent_encoding or "iso-8859-1"

    soup = BeautifulSoup(resp.text, "html.parser")

    print(f"[INFO] {year}-{month:02d} status={resp.status_code} len={len(resp.text)}", flush=True)
    print("[INFO] k_tbl_td:", len(soup.select("td.k_tbl_td")), "tables:", len(soup.select("table")), flush=True)
    print("[SAMPLE]", re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:400], flush=True)

    days_data: dict[str, dict] = {}

    cells = soup.select("td.k_tbl_td")
    for cell in cells:
        tgl_el = cell.select_one(".k_tgl")
        if not tgl_el:
            continue

        day_match = re.search(r"\b([1-9]|[12][0-9]|3[01])\b", tgl_el.get_text(" ", strip=True))
        if not day_match:
            continue

        day_num = int(day_match.group(1))
        date_str = f"{year:04d}-{month:02d}-{day_num:02d}"

        perayaan_el = cell.select_one(".k_perayaan")
        alkitab_el = cell.select_one(".k_alkitab")
        pakaian_el = cell.select_one(".k_pakaian")

        celebration = (
            re.sub(r"\s+", " ", perayaan_el.get_text(" ", strip=True))
            if perayaan_el
            else "Hari Biasa"
        )

        pakaian_text = pakaian_el.get_text(" ", strip=True) if pakaian_el else ""
        color = normalize_color(pakaian_text)

        alkitab_text = alkitab_el.get_text(" | ", strip=True) if alkitab_el else ""
        refs = re.findall(
            r"(?:[1-3]\s?)?[A-Za-z]{2,4}\.?\s*\d+:\d+[\d,\-\sa-z]*",
            alkitab_text,
        )
        cleaned_refs = [r for r in (normalize_reference(x) for x in refs) if r]

        reading_1 = cleaned_refs[0] if len(cleaned_refs) >= 1 else None
        psalm = cleaned_refs[1] if len(cleaned_refs) >= 2 else None
        reading_2 = cleaned_refs[2] if len(cleaned_refs) >= 4 else None
        gospel = cleaned_refs[-1] if len(cleaned_refs) >= 3 else None

        days_data[date_str] = {
            "season": detect_season(celebration, color),
            "color": color,
            "celebration": celebration,
            "readings": {
                "reading_1": reading_1,
                "psalm": psalm,
                "reading_2": reading_2,
                "gospel": gospel,
            },
        }

    if not days_data:
        print(
            f"[DEBUG] {year}-{month:02d}: td.k_tbl_td={len(cells)}, "
            f"len(html)={len(resp.text)}, title={soup.title.get_text(strip=True) if soup.title else '-'}"
        )

    return days_data

def build_year(year: int) -> None:
    year_dir = BASE_OUTPUT_DIR / str(year)
    year_dir.mkdir(parents=True, exist_ok=True)

    all_days: dict[str, dict] = {}
    generated_at = datetime.now(timezone.utc).isoformat()

    for month in range(1, 13):
        month_days = fetch_month_schedule(year, month)
        all_days.update(month_days)

        month_payload = {
            "year": year,
            "month": month,
            "calendar": "ID-KWI",
            "generated_at": generated_at,
            "days": month_days,
        }
        month_file = year_dir / f"{month:02d}.json"
        month_file.write_text(
            json.dumps(month_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    year_payload = {
        "year": year,
        "calendar": "ID-KWI",
        "generated_at": generated_at,
        "total_days": len(all_days),
        "days": all_days,
    }
    year_file = BASE_OUTPUT_DIR / f"{year}.json"
    year_file.write_text(
        json.dumps(year_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    current_year = datetime.now(timezone.utc).year
    target_years = [current_year, current_year + 1]
    for y in target_years:
        try:
            build_year(y)
            print(f"Berhasil membangun JSON liturgi tahun {y}")
        except Exception as exc:
            print(f"Peringatan saat memproses tahun {y}: {exc}")
