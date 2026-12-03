from datetime import date as py_date, datetime, timezone
import json
from pathlib import Path
import re
from bs4 import BeautifulSoup

BASE_DATA_HTML_DIR = Path("data/html")
BASE_OUTPUT_DIR = Path("docs/v1")

# Pemetaan singkatan umum ke singkatan baku LBI Indonesia (73 kitab)
LBI_BOOK_NORMALIZER = {
    "Kej": "Kej",
    "Kel": "Kel",
    "Im": "Im",
    "Bil": "Bil",
    "Ul": "Ul",
    "Yos": "Yos",
    "Hak": "Hak",
    "Rut": "Rut",
    "1Sam": "1Sam",
    "1 Sam": "1Sam",
    "1Sm": "1Sam",
    "1 Sm": "1Sam",
    "2Sam": "2Sam",
    "2 Sam": "2Sam",
    "2Sm": "2Sam",
    "2 Sm": "2Sam",
    "1Raj": "1Raj",
    "1 Raj": "1Raj",
    "2Raj": "2Raj",
    "2 Raj": "2Raj",
    "1Taw": "1Taw",
    "1 Taw": "1Taw",
    "2Taw": "2Taw",
    "2 Taw": "2Taw",
    "Ezr": "Ezr",
    "Neh": "Neh",
    "Tob": "Tob",
    "Ydt": "Ydt",
    "Est": "Est",
    "1Mak": "1Mak",
    "1 Mak": "1Mak",
    "2Mak": "2Mak",
    "2 Mak": "2Mak",
    "Ayb": "Ayb",
    "Mzm": "Mzm",
    "Ams": "Ams",
    "Pkh": "Pkh",
    "Kid": "Kid",
    "Keb": "Keb",
    "Sir": "Sir",
    "Yes": "Yes",
    "Yer": "Yer",
    "Rat": "Rat",
    "Bar": "Bar",
    "Yeh": "Yeh",
    "Dan": "Dan",
    "Hos": "Hos",
    "Yl": "Yl",
    "Am": "Am",
    "Ob": "Ob",
    "Yun": "Yun",
    "Mi": "Mi",
    "Nah": "Nah",
    "Hab": "Hab",
    "Zef": "Zef",
    "Hag": "Hag",
    "Za": "Za",
    "Mal": "Mal",
    "Mat": "Mat",
    "Mrk": "Mrk",
    "Luk": "Luk",
    "Yoh": "Yoh",
    "Kis": "Kis",
    "Rm": "Rm",
    "1Kor": "1Kor",
    "1 Kor": "1Kor",
    "2Kor": "2Kor",
    "2 Kor": "2Kor",
    "Gal": "Gal",
    "Ef": "Ef",
    "Flp": "Flp",
    "Kol": "Kol",
    "1Tes": "1Tes",
    "1 Tes": "1Tes",
    "2Tes": "2Tes",
    "2 Tes": "2Tes",
    "1Tim": "1Tim",
    "1 Tim": "1Tim",
    "2Tim": "2Tim",
    "2 Tim": "2Tim",
    "Tit": "Tit",
    "Flm": "Flm",
    "Ibr": "Ibr",
    "Yak": "Yak",
    "1Ptr": "1Ptr",
    "1 Ptr": "1Ptr",
    "2Ptr": "2Ptr",
    "2 Ptr": "2Ptr",
    "1Yoh": "1Yoh",
    "1 Yoh": "1Yoh",
    "2Yoh": "2Yoh",
    "2 Yoh": "2Yoh",
    "3Yoh": "3Yoh",
    "3 Yoh": "3Yoh",
    "Yud": "Yud",
    "Why": "Why",
}

REF_PATTERN = re.compile(
    r"(?:[1-3]\s?)?[A-Za-z]{2,4}\.?\s*\d+:\d+[\d,\-\sa-z]*",
)
OFFICE_MARKER_PATTERN = re.compile(r"\b(?:BcO|BcE)\b", re.IGNORECASE)


def read_html_file(html_path: Path) -> str:
    """Membaca file HTML lokal dengan mendeteksi charset/encoding yang sesuai."""
    raw_bytes = html_path.read_bytes()

    head_snippet = raw_bytes[:4096].decode("ascii", errors="ignore").lower()
    charset_match = re.search(r"charset=([a-z0-9_-]+)", head_snippet)
    candidates: list[str] = []
    if charset_match:
        candidates.append(charset_match.group(1).strip())
    candidates.extend(["utf-8", "cp1252", "iso-8859-1"])

    tried: set[str] = set()
    for enc in candidates:
        enc_norm = enc.lower()
        if enc_norm in tried:
            continue
        tried.add(enc_norm)
        try:
            return raw_bytes.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue

    return raw_bytes.decode("utf-8", errors="replace")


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
            text = canonical + text[len(alias) :]
            break
    return text


def detect_season(celebration: str, color: str) -> str:
    lower = celebration.lower()
    if "adven" in lower:
        return "Adven"
    if (
        "natal" in lower
        or "penampakan tuhan" in lower
        or "pembaptisan tuhan" in lower
    ):
        return "Natal"
    if (
        "prapaskah" in lower
        or "rabu abu" in lower
        or "pekan suci" in lower
        or "palma" in lower
    ):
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


def strip_after_office_markers(alkitab_el) -> str:
    """
    Mengambil teks bacaan sebelum marker BcO atau BcE.
    Jika ada elemen <br>, <span>, atau penanda teks BcO/BcE, hentikan ekstraksi
    begitu bertemu BcO atau BcE agar bacaan Ofisi/BcE tidak ikut masuk.
    """
    if alkitab_el is None:
        return ""

    collected_parts: list[str] = []
    for node in alkitab_el.descendants:
        if isinstance(node, str):
            text_part = re.sub(r"\s+", " ", node).strip()
            if not text_part:
                continue
            match = OFFICE_MARKER_PATTERN.search(text_part)
            if match:
                before = text_part[: match.start()].strip()
                if before:
                    collected_parts.append(before)
                break
            collected_parts.append(text_part)

    return " | ".join(collected_parts)


def extract_readings_from_text(alkitab_text: str, is_sunday: bool) -> dict[str, str | None]:
    """
    Aturan bacaan:
    - Teks sudah dipotong sebelum BcO / BcE.
    - Hari Senin–Sabtu (is_sunday=False): reading_1, psalm, gospel; reading_2 selalu None.
    - Hari Minggu (is_sunday=True): reading_1, psalm, reading_2 (jika ada), gospel.
    """
    refs = REF_PATTERN.findall(alkitab_text)
    cleaned_refs = [r for r in (normalize_reference(x) for x in refs) if r]

    if is_sunday:
        reading_1 = cleaned_refs[0] if len(cleaned_refs) >= 1 else None
        psalm = cleaned_refs[1] if len(cleaned_refs) >= 2 else None
        if len(cleaned_refs) >= 4:
            reading_2 = cleaned_refs[2]
            gospel = cleaned_refs[3]
        elif len(cleaned_refs) == 3:
            reading_2 = None
            gospel = cleaned_refs[2]
        else:
            reading_2 = None
            gospel = None
    else:
        reading_1 = cleaned_refs[0] if len(cleaned_refs) >= 1 else None
        psalm = cleaned_refs[1] if len(cleaned_refs) >= 2 else None
        reading_2 = None
        gospel = cleaned_refs[2] if len(cleaned_refs) >= 3 else None

    return {
        "reading_1": reading_1,
        "psalm": psalm,
        "reading_2": reading_2,
        "gospel": gospel,
    }


def parse_month_html(year: int, month: int) -> dict[str, dict] | None:
    """
    Membaca dan mem-parsing file lokal data/html/{year}/{month:02d}.html.
    Mengembalikan None jika file belum ada (agar data lama tidak tertimpa).
    """
    html_file = BASE_DATA_HTML_DIR / f"{year:04d}" / f"{month:02d}.html"
    if not html_file.exists():
        print(
            f"[INFO] Lewati {year}-{month:02d}: {html_file} tidak ditemukan.",
            flush=True,
        )
        return None

    html_text = read_html_file(html_file)
    soup = BeautifulSoup(html_text, "html.parser")
    days_data: dict[str, dict] = {}

    cells = soup.select("td.k_tbl_td")
    for cell in cells:
        tgl_el = cell.select_one(".k_tgl")
        if not tgl_el:
            continue

        day_match = re.search(
            r"\b([1-9]|[12][0-9]|3[01])\b", tgl_el.get_text(" ", strip=True)
        )
        if not day_match:
            continue

        day_num = int(day_match.group(1))
        try:
            current_dt = py_date(year, month, day_num)
        except ValueError:
            continue

        date_str = current_dt.isoformat()
        # Di Python weekday(): Senin=0 .. Sabtu=5, Minggu=6
        is_sunday = current_dt.weekday() == 6

        perayaan_el = cell.select_one(".k_perayaan")
        alkitab_el = cell.select_one(".k_alkitab")
        pakaian_el = cell.select_one(".k_pakaian")

        if perayaan_el:
            celebration = re.sub(r"\s+", " ", perayaan_el.get_text(" ", strip=True))
        else:
            lines = [
                line.strip()
                for line in cell.get_text("\n").splitlines()
                if line.strip()
            ]
            celebration = lines[1] if len(lines) > 1 else "Hari Biasa"

        pakaian_text = pakaian_el.get_text(" ", strip=True) if pakaian_el else ""
        if not pakaian_text:
            pakaian_text = (
                " ".join(cell.get("class", [])) + " " + (cell.get("style") or "")
            )
        color = normalize_color(pakaian_text)

        alkitab_before_office = (
            strip_after_office_markers(alkitab_el)
            if alkitab_el
            else strip_after_office_markers(cell)
        )
        readings = extract_readings_from_text(
            alkitab_before_office, is_sunday=is_sunday
        )

        days_data[date_str] = {
            "season": detect_season(celebration, color),
            "color": color,
            "celebration": celebration,
            "reading_1": readings["reading_1"],
            "psalm": readings["psalm"],
            "reading_2": readings["reading_2"],
            "gospel": readings["gospel"],
        }

    print(
        f"[OK] {year}-{month:02d}: {len(days_data)} tanggal ter-parse dari {html_file}",
        flush=True,
    )
    return days_data


def load_existing_year_days(year: int) -> dict[str, dict]:
    """Memuat data hari yang sudah ada di docs/v1/{year}.json jika tersedia."""
    year_file = BASE_OUTPUT_DIR / f"{year:04d}.json"
    if not year_file.exists():
        return {}
    try:
        payload = json.loads(year_file.read_text(encoding="utf-8"))
        if isinstance(payload.get("days"), dict):
            return payload["days"]
    except Exception as exc:
        print(f"[WARN] Gagal membaca {year_file} lama: {exc}", flush=True)
    return {}


def build_year(year: int) -> None:
    year_dir = BASE_OUTPUT_DIR / f"{year:04d}"
    year_dir.mkdir(parents=True, exist_ok=True)

    merged_days: dict[str, dict] = load_existing_year_days(year)
    generated_at = datetime.now(timezone.utc).isoformat()
    has_any_update = False

    for month in range(1, 13):
        parsed_days = parse_month_html(year, month)
        if parsed_days is None:
            continue

        month_file = year_dir / f"{month:02d}.json"
        if not parsed_days:
            print(
                f"[WARN] Hasil parse {year}-{month:02d} kosong; file {month_file} tidak ditulis/ditimpa.",
                flush=True,
            )
            continue

        month_payload = {
            "year": year,
            "month": month,
            "calendar": "ID-KWI",
            "generated_at": generated_at,
            "total_days": len(parsed_days),
            "days": parsed_days,
        }
        month_file.write_text(
            json.dumps(month_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        prefix = f"{year:04d}-{month:02d}-"
        for existing_key in [k for k in merged_days if k.startswith(prefix)]:
            del merged_days[existing_key]
        merged_days.update(parsed_days)
        has_any_update = True

    if merged_days and (
        has_any_update or not (BASE_OUTPUT_DIR / f"{year:04d}.json").exists()
    ):
        sorted_days = dict(sorted(merged_days.items()))
        year_payload = {
            "year": year,
            "calendar": "ID-KWI",
            "generated_at": generated_at,
            "total_days": len(sorted_days),
            "days": sorted_days,
        }
        year_file = BASE_OUTPUT_DIR / f"{year:04d}.json"
        year_file.write_text(
            json.dumps(year_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"[DONE] Menyimpan {year_file} ({len(sorted_days)} hari)", flush=True)


if __name__ == "__main__":
    current_year = datetime.now(timezone.utc).year
    for target_year in [current_year, current_year + 1]:
        build_year(target_year)
