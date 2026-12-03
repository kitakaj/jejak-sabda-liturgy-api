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
    """
    Mengambil halaman kalender liturgi bulanan Indonesia dan mem-parsing setiap tanggal.
    Sesuaikan selektor HTML bila struktur sumber diperbarui.
    """
    url = f"https://www.imankatolik.or.id/kalender.php?b={month}&t={year}"
    headers = {"User-Agent": "JejakSabda-LiturgyBot/1.0"}
    resp = requests.get(url, headers=headers, timeout=25)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    days_data: dict[str, dict] = {}

    for cell in soup.select("td"):
        day_link = cell.select_one("a[href*='kal_tgl']")
        if not day_link:
            continue

        day_num_match = re.search(r"\d+", day_link.get_text(strip=True))
        if not day_num_match:
            continue

        day_num = int(day_num_match.group())
        date_str = f"{year:04d}-{month:02d}-{day_num:02d}"

        raw_lines = [line.strip() for line in cell.get_text("\n").splitlines() if line.strip()]
        celebration = raw_lines[1] if len(raw_lines) > 1 else "Hari Biasa"

        # Deteksi warna dari atribut class/style atau teks sel
        cell_attr = " ".join(cell.get("class", [])) + " " + (cell.get("style") or "")
        color = normalize_color(cell_attr)

        # Ekstrak pola rujukan ayat (mis. Yes. 26:1-6, Mzm. 118:1,8-9, Mat. 7:21,24-27)
        joined_text = " | ".join(raw_lines)
        refs = re.findall(
            r"(?:[1-3]\s?)?[A-Za-z]{2,4}\.?\s*\d+:\d+[\d,\-\sa-z]*",
            joined_text,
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
