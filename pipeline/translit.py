"""English renderings of narrator names, so readers who do not read Arabic
can follow a chain.

The dictionary below covers the ~700 name tokens that make up about 98% of
name usage in the chains (weighted by how often each narrator transmits),
written in common English spelling ("Abu Hurayra", "al-Zuhri"). Rarer tokens
fall back to a letter-by-letter rendering, and the result is flagged as
approximate. The Arabic name is always shown beside the English one: the
Arabic is the record, the English is a reading aid.
"""

from __future__ import annotations

import re

import sys  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.arabic import fold

_PAIRS = """
بن:ibn بنت:bint ابن:ibn ابو:Abu ابي:Abi ام:Umm عبد:Abd الله:Allah محمد:Muhammad القرشي:al-Qurashi
الانصاري:al-Ansari سعيد:Sa'id عمر:Umar الرحمن:al-Rahman عمرو:Amr يحيي:Yahya الاسدي:al-Asadi الزهري:al-Zuhri
العدوي:al-Adawi مالك:Malik سليمان:Sulayman الدوسي:al-Dawsi انس:Anas يزيد:Yazid بكر:Bakr هريره:Hurayra علي:Ali
سفيان:Sufyan شهاب:Shihab الازدي:al-Azdi الثقفي:al-Thaqafi سلمه:Salama سعد:Sa'd عبيد:Ubayd ابراهيم:Ibrahim
الحجاج:al-Hajjaj اسحاق:Ishaq العبسي:al-Absi الصديق:al-Siddiq عايشه:A'isha العتكي:al-Ataki الهمداني:al-Hamdani
شعبه:Shu'ba العباس:al-Abbas اسماعيل:Isma'il شيبه:Shayba عروه:Urwa هشام:Hisham خالد:Khalid زيد:Zayd العبدي:al-Abdi
موسي:Musa السلمي:al-Sulami مولي:mawla نافع:Nafi' احمد:Ahmad الهلالي:al-Hilali التميمي:al-Tamimi قتيبه:Qutayba
مسلم:Muslim حماد:Hammad يونس:Yunus الاصبحي:al-Asbahi عثمان:Uthman جعفر:Ja'far الزبير:al-Zubayr السدوسي:al-Sadusi
جابر:Jabir عيينه:Uyayna صالح:Salih حميد:Humayd الهذلي:al-Hudhali مهران:Mihran النخعي:al-Nakha'i المروزي:al-Marwazi
الحارث:al-Harith الاعمش:al-A'mash الثوري:al-Thawri البصري:al-Basri وهب:Wahb قيس:Qays الفهمي:al-Fahmi قتاده:Qatada
الليث:al-Layth التيمي:al-Taymi الحسن:al-Hasan دعامه:Di'ama ايوب:Ayyub العنبري:al-Anbari حرب:Harb منصور:Mansur
الضبي:al-Dabbi السبيعي:al-Sabi'i الهاشمي:al-Hashimi همام:Hammam العنزي:al-Anazi بشار:Bashshar مسعود:Mas'ud
المثني:al-Muthanna المكي:al-Makki عامر:Amir الرواسي:al-Ru'asi دينار:Dinar وكيع:Waki' عطاء:Ata' القطان:al-Qattan
الباهلي:al-Bahili الجراح:al-Jarrah كثير:Kathir العلاء:al-Ala' البجلي:al-Bajali الاموي:al-Umawi الليثي:al-Laythi
شعيب:Shu'ayb الحضرمي:al-Hadrami معاذ:Mu'adh زهير:Zuhayr جرير:Jarir الملك:al-Malik الايلي:al-Ayli الطايي:al-Ta'i
ثابت:Thabit معمر:Ma'mar العزيز:al-Aziz السمان:al-Samman الاسلمي:al-Aslami الاشعري:al-Ash'ari يوسف:Yusuf نمير:Numayr
معاويه:Mu'awiya داود:Dawud الجمحي:al-Jumahi الوليد:al-Walid سالم:Salim القاسم:al-Qasim راهويه:Rahawayh الخدري:al-Khudri
جريج:Jurayj الحميري:al-Himyari الحارثي:al-Harithi القيسي:al-Qaysi عيسي:Isa اليشكري:al-Yashkuri الكندي:al-Kindi
يعقوب:Ya'qub جبير:Jubayr السختياني:al-Sakhtiyani الكوفي:al-Kufi العامري:al-Amiri الرزاق:al-Razzaq الحميد:al-Hamid
مسدد:Musaddad مسرهد:Musarhad هارون:Harun عاصم:Asim الحرشي:al-Harashi السهمي:al-Sahmi الخزاعي:al-Khuza'i اسامه:Usama
الحسين:al-Husayn رافع:Rafi' زياد:Ziyad اسلم:Aslam الاعلي:al-A'la حفص:Hafs المبارك:al-Mubarak كيسان:Kaysan الحكم:al-Hakam
الاعرج:al-A'raj الحنظلي:al-Hanzali المسيب:al-Musayyib الجهني:al-Juhani الجعفي:al-Ju'fi الفضل:al-Fadl السعدي:al-Sa'di
اليماني:al-Yamani بشر:Bishr التجيبي:al-Tujibi الاسود:al-Aswad رباح:Rabah طالب:Talib بشير:Bashir الاعمي:al-A'ma
خازم:Khazim حبيب:Habib نصر:Nasr البناني:al-Bunani عقبه:Uqba القشيري:al-Qushayri عكرمه:Ikrima المخزومي:al-Makhzumi
النيسابوري:al-Naysaburi الواسطي:al-Wasiti سهل:Sahl المعتمر:al-Mu'tamir سليم:Sulaym الكلاعي:al-Kala'i الذهلي:al-Dhuhli
الشيباني:al-Shaybani المزني:al-Muzani سويد:Suwayd الفزاري:al-Fazari عمار:Ammar المغيره:al-Mughira مهدي:Mahdi عباس:Abbas
حمزه:Hamza يسار:Yasar عليه:Ulayya عمران:Imran ذكوان:Dhakwan الدستوايي:al-Dastuwa'i مسلمه:Maslama الخطاب:al-Khattab
حاتم:Hatim سيرين:Sirin التبوذكي:al-Tabudhaki الانصاريه:al-Ansariyya هرمز:Hurmuz الشعبي:al-Sha'bi شقيق:Shaqiq حجر:Hujr
المدني:al-Madani سلام:Sallam طلحه:Talha محمود:Mahmud الفضيل:al-Fudayl هلال:Hilal الحنفي:al-Hanafi طاوس:Tawus بكير:Bukayr
كعب:Ka'b الجرمي:al-Jarmi الغفاري:al-Ghifari الوارث:al-Warith عبده:Abda السري:al-Sari العدني:al-Adani حازم:Hazim
غيلان:Ghaylan عباد:Abbad الاودي:al-Awdi المقبري:al-Maqburi الاشجعي:al-Ashja'i علقمه:Alqama عمير:Umayr مخلد:Makhlad
عقيل:Uqayl الكشي:al-Kashshi هناد:Hannad الاوزاعي:al-Awza'i المرادي:al-Muradi زكريا:Zakariyya الوضاح:al-Waddah
الضبعي:al-Duba'i عروبه:Aruba اياس:Iyas حكيم:Hakim ادم:Adam البراء:al-Bara' المنذر:al-Mundhir ربيعه:Rabi'a عماره:Umara
بريده:Burayda عياش:Ayyash الضحاك:al-Dahhak العيشي:al-Ayshi مجاهد:Mujahid اسم:ism مبهم:mubham عباده:Ubada جبر:Jabr
مسروق:Masruq عازب:Azib الربيع:al-Rabi' الهجيمي:al-Hujaymi مره:Murra حسان:Hassan عجلان:Ajlan هشيم:Hushaym الوهاب:al-Wahhab
الطويل:al-Tawil الساعدي:al-Sa'idi الفلاس:al-Fallas زريع:Zuray' ميمون:Maymun المحاربي:al-Muharibi النبي:al-Nabi عون:Awn
شريك:Sharik المديني:al-Madini عوف:Awf المصري:al-Misri سمره:Samura اميه:Umayya المصيصي:al-Massisi زايده:Za'ida سهيل:Suhayl
المجيد:al-Majid الملايي:al-Mula'i يعلي:Ya'la البهراني:al-Bahrani عدي:Adi سماك:Simak الاحول:al-Ahwal حرمله:Harmala
بلال:Bilal ربعي:Rib'i الجحدري:al-Jahdari السايب:al-Sa'ib الاجدع:al-Ajda' ادريس:Idris العوذي:al-Awdhi زوج:zawj
الحذاء:al-Hadhdha' عبيده:Ubayda اسراييل:Isra'il برده:Burda الواحد:al-Wahid الجزري:al-Jazari الكوسج:al-Kawsaj
وقاص:Waqqas الحصين:al-Husayn حيان:Hayyan شيبان:Shayban دكين:Dukayn مروان:Marwan اويس:Uways الناقد:al-Naqid
الطيالسي:al-Tayalisi عفان:Affan النعمان:al-Nu'man الصباح:al-Sabbah شريح:Shurayh ميسره:Maysara الشامي:al-Shami
النضر:al-Nadr اللخمي:al-Lakhmi العمي:al-Ammi ذر:Dharr عتيبه:Utayba العنسي:al-Ansi النهدي:al-Nahdi قدامه:Qudama
صفوان:Safwan غياث:Ghiyath المازني:al-Mazini الخولاني:al-Khawlani سلمان:Salman ابان:Aban طرخان:Tarkhan النبيل:al-Nabil
معتمر:Mu'tamir البغوي:al-Baghawi القرشيه:al-Qurashiyya الدراوردي:al-Darawardi عطيه:Atiyya منيع:Mani' عمره:Amra
حنبل:Hanbal الرقاشي:al-Raqashi روح:Rawh جندب:Jundub اوس:Aws القاضي:al-Qadi خلف:Khalaf وهيب:Wuhayb حذيفه:Hudhayfa
العوفي:al-Awfi مليكه:Mulayka المفضل:al-Mufaddal رمح:Rumh الهروي:al-Harawi الصمد:al-Samad العجلي:al-Ijli اسماء:Asma'
الواشحي:al-Washihi الحزامي:al-Hizami العقيلي:al-Uqayli مسهر:Mushir اليمان:al-Yaman مريم:Maryam نفيع:Nufay' ليلي:Layla
الحبشي:al-Habashi السوايي:al-Suwa'i البزاز:al-Bazzaz صهيب:Suhayb الخراساني:al-Khurasani المنكدر:al-Munkadir
البغدادي:al-Baghdadi الجعد:al-Ja'd الجشمي:al-Jushami فيروز:Fayruz حفصه:Hafsa اوفي:Awfa السمين:al-Samin اشعث:Ash'ath
ميمونه:Maymuna حصين:Husayn الفراهيدي:al-Farahidi الديلي:al-Dili مرثد:Marthad الكلبي:al-Kalbi هند:Hind الرازي:al-Razi
الكناني:al-Kinani عياض:Iyad الصامت:al-Samit سنان:Sinan الكلابي:al-Kilabi منبه:Munabbih مطرف:Mutarrif الحراني:al-Harrani
شداد:Shaddad فاطمه:Fatima ذيب:Dhi'b الجريري:al-Jurayri زرعه:Zur'a الحجازي:al-Hijazi بقيه:Baqiyya زينب:Zaynab معن:Ma'n
الزبيدي:al-Zubaydi اسد:Asad مسكين:Miskin حريث:Hurayth هاشم:Hashim الدارمي:al-Darimi كريب:Kurayb خديج:Khadij
المعافري:al-Ma'afiri الطحان:al-Tahhan هاني:Hani' الزبيري:al-Zubayri حبان:Hibban القاري:al-Qari' الحداني:al-Huddani
صبيح:Subayh القضاعي:al-Quda'i الحصيب:al-Husayb مقسم:Miqsam الزرقي:al-Zuraqi عتبه:Utba مسروح:Masruh وحشيه:Wahshiyya
الحرقي:al-Huraqi راشد:Rashid واقد:Waqid صفيه:Safiyya العطار:al-Attar وايل:Wa'il مسعر:Mis'ar طارق:Tariq كدام:Kidam
الباقر:al-Baqir بسر:Busr الفريابي:al-Firyabi تميم:Tamim مخرمه:Makhrama القزاز:al-Qazzaz الجعفري:al-Ja'fari شبيب:Shabib
الهاد:al-Had سوار:Sawwar الوادعي:al-Wadi'i المنهال:al-Minhal المعلم:al-Mu'allim بهز:Bahz البيكندي:al-Baykandi مسعده:Mas'ada
الحباب:al-Hubab المهري:al-Mahri قبيصه:Qabisa مصعب:Mus'ab كليب:Kulayb الرحيم:al-Rahim الرحبي:al-Rahabi عزه:Azza
خلاد:Khallad حيوه:Haywa فضاله:Fadala النسايي:al-Nasa'i شميل:Shumayl معبد:Ma'bad الهلاليه:al-Hilaliyya المقدام:al-Miqdam
سيار:Sayyar السامي:al-Sami الطايفي:al-Ta'ifi كهيل:Kuhayl القعقاع:al-Qa'qa' بريد:Burayd قره:Qurra معدان:Ma'dan
الاسديه:al-Asadiyya رجاء:Raja' الصادق:al-Sadiq المخزوميه:al-Makhzumiyya العدويه:al-Adawiyya واصل:Wasil ثور:Thawr
شرحبيل:Shurahbil طهمان:Tahman النوفلي:al-Nawfali ثعلبه:Tha'laba العوام:al-Awwam الناجي:al-Naji نجيح:Najih خليفه:Khalifa
رفاعه:Rifa'a السلولي:al-Saluli طريف:Tarif الغافقي:al-Ghafiqi لهيعه:Lahi'a ارطاه:Artat الاكوع:al-Akwa' النجود:al-Nujud
فليح:Fulayh المعلي:al-Mu'alla معقل:Ma'qil حنظله:Hanzala الاحمسي:al-Ahmasi الثعلبي:al-Tha'labi فديك:Fudayk ارقم:Arqam
الصنعاني:al-San'ani الفارسي:al-Farisi مطعم:Mut'im اليامي:al-Yami الطوسي:al-Tusi المسعودي:al-Mas'udi جويريه:Juwayriya
ثوبان:Thawban حراش:Hirash سيف:Sayf العمري:al-Umari شبابه:Shababa صدقه:Sadaqa الكريم:al-Karim المسور:al-Miswar
خباب:Khabbab حوشب:Hawshab الاوسي:al-Awsi مقاتل:Muqatil اعين:A'yan المطلب:al-Muttalib جميله:Jamila نعيم:Nu'aym زراره:Zurara
واثله:Wathila السكوني:al-Sakuni البخاري:al-Bukhari زاذان:Zadhan الشاعر:al-Sha'ir الغساني:al-Ghassani التنوخي:al-Tanukhi
رمله:Ramla العظيم:al-Azim زين:Zayn العابدين:al-Abidin الاعرابي:al-A'rabi الماجشون:al-Majishun الخزرجي:al-Khazraji
البلخي:al-Balkhi البكري:al-Bakri المذحجي:al-Madhhiji ياسر:Yasir جميل:Jamil الحميدي:al-Humaydi ربه:Rabbih ثمامه:Thumama
الهيثم:al-Haytham الضمري:al-Damri اسعد:As'ad مجالد:Mujalid قزعه:Qaza'a ضمره:Damra الاعور:al-A'war الجوهري:al-Jawhari
حيي:Huyayy مغفل:Mughaffal مكحول:Makhul الحلبي:al-Halabi الدمشقي:al-Dimashqi مطر:Matar ايمن:Ayman الغطفاني:al-Ghatafani
المختار:al-Mukhtar حارثه:Haritha خبيب:Khubayb الجبار:al-Jabbar خارجه:Kharija فروه:Farwa نوح:Nuh العاص:al-As
مرزوق:Marzuq عنبسه:Anbasa خيثمه:Khaythama هدبه:Hudba الهاشميه:al-Hashimiyya جبله:Jabala معروف:Ma'ruf الزناد:al-Zinad
الوراق:al-Warraq القدوس:al-Quddus جامع:Jami' الاحنف:al-Ahnaf غالب:Ghalib مكي:Makki الصلت:al-Salt عبدالله:Abdullah
الدارقطني:al-Daraqutni الترمذي:al-Tirmidhi السجستاني:al-Sijistani الرملي:al-Ramli الحمصي:al-Himsi الانصار:al-Ansar
المقدسي:al-Maqdisi الخطابي:al-Khattabi جبريل:Jibril اسيد:Usayd الحنفيه:al-Hanafiyya المهاجر:al-Muhajir شهر:Shahr
العتواري:al-Utwari دثار:Dithar اسباط:Asbat السلام:al-Salam الايادي:al-Iyadi بكار:Bakkar الحماني:al-Himmani الطنافسي:al-Tanafisi
"""

DICT: dict[str, str] = {}
for pair in _PAIRS.split():
    k, v = pair.split(":", 1)
    DICT[fold(k)] = v

_LETTER = {
    "ا": "a", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh", "د": "d", "ذ": "dh", "ر": "r",
    "ز": "z", "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "ع": "'", "غ": "gh", "ف": "f",
    "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "w", "ي": "y", "ء": "'",
}


def _fallback(token: str) -> str:
    base, prefix = token, ""
    if token.startswith("ال") and len(token) > 3:
        base, prefix = token[2:], "al-"
    s = "".join(_LETTER.get(ch, "") for ch in base)
    return prefix + (s[:1].upper() + s[1:] if s else s)


def transliterate(name_ar: str | None) -> tuple[str, bool]:
    """Return (English rendering, exact). `exact` is False when any token
    fell back to the letter-by-letter rendering."""
    if not name_ar:
        return "", True
    out, exact = [], True
    toks = fold(name_ar).split()
    i = 0
    while i < len(toks):
        t = toks[i]
        # "Abd" + divine name -> "Abd al-Rahman", "Abd Allah" -> "Abdullah"
        if t == "عبد" and i + 1 < len(toks):
            nxt = toks[i + 1]
            if nxt == "الله":
                out.append("Abdullah")
            else:
                rendered = DICT.get(nxt)
                if rendered is None:
                    rendered, exact = _fallback(nxt), False
                out.append("Abd " + rendered)
            i += 2
            continue
        r = DICT.get(t)
        if r is None:
            r, exact = _fallback(t), False
        out.append(r)
        i += 1
    s = " ".join(out)
    s = re.sub(r"\b(ibn|bint|Abu|Abi|Umm)\b(?= ibn)", r"\1", s)
    if s:
        s = s[0].upper() + s[1:]
    return s, exact
