"""Places named in the narrator records, with English names and coordinates.

Coordinates are those of the historical city (or, for a region such as
Khurasan or al-Sham, of its main early centre, marked kind="region"). Only
places *recorded* in the dictionaries as where a narrator lived, died or
travelled are used; ISNAD never infers a place from a nisba.
"""

from __future__ import annotations

import sys  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.arabic import fold

# folded Arabic name: (English, lat, lon, kind)
_PLACES = {
    "البصره": ("Basra", 30.51, 47.81, "city"),
    "الكوفه": ("Kufa", 32.03, 44.40, "city"),
    "المدينه": ("Medina", 24.47, 39.61, "city"),
    "بغداد": ("Baghdad", 33.31, 44.36, "city"),
    "مصر": ("Egypt (Fustat)", 30.01, 31.23, "region"),
    "مكه": ("Mecca", 21.42, 39.83, "city"),
    "الشام": ("al-Sham (Syria)", 33.51, 36.29, "region"),
    "دمشق": ("Damascus", 33.51, 36.29, "city"),
    "نيسابور": ("Nishapur", 36.21, 58.80, "city"),
    "حمص": ("Homs", 34.73, 36.71, "city"),
    "الري": ("Rayy", 35.59, 51.44, "city"),
    "الحجاز": ("Hijaz", 23.00, 39.50, "region"),
    "خراسان": ("Khurasan", 36.30, 59.60, "region"),
    "واسط": ("Wasit", 32.19, 46.29, "city"),
    "مرو": ("Merv", 37.66, 62.19, "city"),
    "العراق": ("Iraq", 32.50, 44.40, "region"),
    "اصبهان": ("Isfahan", 32.65, 51.67, "city"),
    "الرقه": ("Raqqa", 35.95, 39.01, "city"),
    "اليمن": ("Yemen", 15.35, 44.21, "region"),
    "حران": ("Harran", 36.86, 39.03, "city"),
    "الجزيره": ("al-Jazira", 36.00, 41.00, "region"),
    "الرمله": ("Ramla", 31.93, 34.87, "city"),
    "اليمامه": ("al-Yamama", 24.20, 47.30, "region"),
    "الاسكندريه": ("Alexandria", 31.20, 29.92, "city"),
    "حضرموت": ("Hadramawt", 15.93, 48.79, "region"),
    "طرسوس": ("Tarsus", 36.92, 34.89, "city"),
    "هراه": ("Herat", 34.35, 62.20, "city"),
    "الموصل": ("Mosul", 36.34, 43.13, "city"),
    "المداين": ("al-Mada'in", 33.09, 44.58, "city"),
    "المصيصه": ("al-Massisa", 36.95, 35.62, "city"),
    "بخاري": ("Bukhara", 39.77, 64.42, "city"),
    "صنعاء": ("Sana'a", 15.37, 44.19, "city"),
    "بلخ": ("Balkh", 36.76, 66.90, "city"),
    "افريقيه": ("Ifriqiya (Kairouan)", 35.68, 10.10, "region"),
    "سر من راي": ("Samarra", 34.20, 43.87, "city"),
    "سامراء": ("Samarra", 34.20, 43.87, "city"),
    "سامرا": ("Samarra", 34.20, 43.87, "city"),
    "عسقلان": ("Ascalon", 31.67, 34.55, "city"),
    "فلسطين": ("Palestine", 31.80, 35.00, "region"),
    "همذان": ("Hamadan", 34.80, 48.51, "city"),
    "همدان": ("Hamadan", 34.80, 48.51, "city"),
    "حلب": ("Aleppo", 36.20, 37.16, "city"),
    "جرجان": ("Jurjan", 37.25, 54.75, "city"),
    "بيت المقدس": ("Jerusalem", 31.78, 35.23, "city"),
    "القدس": ("Jerusalem", 31.78, 35.23, "city"),
    "الطايف": ("Ta'if", 21.27, 40.42, "city"),
    "الاهواز": ("Ahvaz", 31.32, 48.67, "city"),
    "الحبشه": ("Abyssinia", 14.13, 38.72, "region"),
    "سمرقند": ("Samarkand", 39.65, 66.96, "city"),
    "الاردن": ("al-Urdunn (Jordan)", 32.70, 35.57, "region"),
    "بيروت": ("Beirut", 33.89, 35.50, "city"),
    "قزوين": ("Qazvin", 36.27, 50.00, "city"),
    "انطاكيه": ("Antioch", 36.20, 36.16, "city"),
    "انطاكيا": ("Antioch", 36.20, 36.16, "city"),
    "فارس": ("Fars", 29.60, 52.53, "region"),
    "بلاد فارس": ("Fars", 29.60, 52.53, "region"),
    "نسا": ("Nasa", 38.00, 58.20, "city"),
    "سجستان": ("Sistan", 31.00, 61.50, "region"),
    "سرخس": ("Sarakhs", 36.54, 61.16, "city"),
    "زبيد": ("Zabid", 14.20, 43.32, "city"),
    "كرمان": ("Kerman", 30.28, 57.08, "city"),
    "تنيس": ("Tinnis", 31.19, 32.23, "city"),
    "الانبار": ("al-Anbar", 33.37, 43.72, "city"),
    "المغرب": ("al-Maghrib", 34.00, -5.00, "region"),
    "ايله": ("Ayla", 29.53, 35.00, "city"),
    "اذنه": ("Adana", 37.00, 35.32, "city"),
    "داريا": ("Darayya", 33.46, 36.24, "city"),
    "تستر": ("Tustar", 32.05, 48.85, "city"),
    "ترمذ": ("Tirmidh", 37.22, 67.28, "city"),
    "طوس": ("Tus", 36.48, 59.51, "city"),
    "طبرستان": ("Tabaristan", 36.50, 52.50, "region"),
    "صور": ("Tyre", 33.27, 35.20, "city"),
    "صفين": ("Siffin", 35.95, 39.00, "city"),
    "الربذه": ("al-Rabadha", 24.62, 41.04, "city"),
    "شيراز": ("Shiraz", 29.59, 52.58, "city"),
    "حلوان": ("Hulwan", 34.45, 45.85, "city"),
    "الاندلس": ("al-Andalus (Cordoba)", 37.88, -4.78, "region"),
    "الرصافه": ("al-Rusafa", 33.35, 44.39, "city"),
    "برقه": ("Barqa", 32.50, 20.83, "region"),
    "البحرين": ("al-Bahrayn", 25.50, 49.60, "region"),
    "ارمينيه": ("Armenia", 40.18, 44.51, "region"),
    "القيروان": ("Kairouan", 35.68, 10.10, "city"),
    "نصيبين": ("Nisibis", 37.07, 41.22, "city"),
    "قرقيسيا": ("Qarqisiya", 35.16, 40.43, "city"),
    "الرها": ("Edessa", 37.16, 38.79, "city"),
    "طبريه": ("Tiberias", 32.79, 35.53, "city"),
    "خوارزم": ("Khwarazm", 41.38, 60.36, "region"),
    "اسفرايين": ("Isfara'in", 37.07, 57.51, "city"),
    "عبادان": ("Abadan", 30.34, 48.30, "city"),
    "نهاوند": ("Nahavand", 34.19, 48.37, "city"),
    "عمان": ("Oman", 23.60, 58.40, "region"),
    "الدينور": ("Dinawar", 34.58, 47.43, "city"),
    "مرو الروذ": ("Marw al-Rudh", 35.93, 63.13, "city"),
    "دمياط": ("Damietta", 31.42, 31.81, "city"),
    "الكرخ": ("al-Karkh (Baghdad)", 33.32, 44.37, "city"),
    "الحره": ("al-Harra (Medina)", 24.45, 39.57, "city"),
    "قديد": ("Qudayd", 22.33, 39.13, "city"),
    "الطالقان": ("Talaqan", 36.75, 69.53, "city"),
    "طالقان": ("Talaqan", 36.75, 69.53, "city"),
    "جبله": ("Jableh", 35.36, 35.92, "city"),
    "قومس": ("Qumis", 36.16, 54.35, "region"),
    "الحيره": ("al-Hira", 31.88, 44.45, "city"),
    "البصره الكوفه": ("Basra", 30.51, 47.81, "city"),
    "حنين": ("Hunayn", 21.40, 40.10, "city"),
    "خيبر": ("Khaybar", 25.70, 39.29, "city"),
    "تبوك": ("Tabuk", 28.38, 36.57, "city"),
    "بدر": ("Badr", 23.78, 38.79, "city"),
    "احد": ("Uhud", 24.50, 39.61, "city"),
    "البقيع": ("al-Baqi' (Medina)", 24.47, 39.62, "city"),
    "مني": ("Mina", 21.41, 39.89, "city"),
    "عرفه": ("Arafat", 21.35, 39.98, "city"),
}

PLACES = {fold(k): v for k, v in _PLACES.items()}


def lookup(raw: str | None):
    """Arabic place string -> (key, English, lat, lon, kind) or None.
    Leading conjunction و ("wa-Baghdad") and the prefixes نزيل / سكن are dropped."""
    if not raw:
        return None
    key = fold(raw)
    for prefix in ("نزيل ", "سكن ", "من اهل "):
        if key.startswith(prefix):
            key = key[len(prefix):]
    if key not in PLACES and key.startswith("و") and key[1:] in PLACES:
        key = key[1:]
    hit = PLACES.get(key)
    if hit is None:
        return None
    return (key, *hit)


def split_places(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [p.strip() for p in raw.replace("،", ",").split(",") if p.strip()]
