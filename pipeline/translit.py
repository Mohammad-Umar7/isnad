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

# Added after the 2026-11 narrator audit: the commonest tokens that used to fall back to
# letter-by-letter spelling, including Companions and Mothers of the Believers
# ("Mu'adh ibn Jbl", "Swdh bint Zm'h", "Fatima bint Rswl Allah" before).
_PAIRS_2 = """
رسول:Rasul سوده:Sawda زمعه:Zam'a جحش:Jahsh النضيريه:al-Nadiriyya الشافعي:al-Shafi'i السبط:al-Sibt جبل:Jabal
عويمر:Uwaymir صدي:Sudayy فاخته:Fakhita حزام:Hizam الاصم:al-Asamm مكتوم:Maktum جعشم:Ju'shum سراقه:Suraqa
المدلجي:al-Mudliji معوذ:Mu'awwidh حسيل:Husayl الخطمي:al-Khatmi الجندعي:al-Junda'i العتقي:al-Utaqi
الجرجرايي:al-Jarjara'i الابناوي:al-Abnawi النصري:al-Nasri الانماطي:al-Anmati المقابري:al-Maqabiri سمي:Sumayy
المسمعي:al-Misma'i حبيش:Hubaysh الاويسي:al-Uwaysi الشعثاء:al-Sha'tha' اليزني:al-Yazani الاغر:al-Agharr
الرهاوي:al-Ruhawi القطواني:al-Qatawani الصدفي:al-Sadafi الحبطي:al-Habati دحيم:Duhaym نفير:Nufayr بكره:Bakra
البرساني:al-Bursani السيناني:al-Sinani المقدمي:al-Muqaddami الازرق:al-Azraq بجدد:Bujdud الصواف:al-Sawwaf
الرياحي:al-Riyahi الامويه:al-Umawiyya زر:Zirr عجره:Ujra المودب:al-Mu'addib النميري:al-Numayri غزوان:Ghazwan
لبابه:Lubaba الفهريه:al-Fihriyya عراك:Irak خشرم:Khashram الرقي:al-Raqqi حنين:Hunayn محارب:Muharib
مقلاص:Miqlas يساف:Yisaf الجدلي:al-Jadali طلق:Talq ملحان:Milhan الربعي:al-Rab'i السلماني:al-Salmani بيان:Bayan
مومل:Mu'ammal الراي:al-Ra'y منيه:Munya الراسبي:al-Rasibi العسكري:al-Askari الاشهلي:al-Ashhali الكبير:al-Kabir
علاقه:Ilaqa الغبري:al-Ghubari نهيك:Nahik الهنايي:al-Huna'i اليمامي:al-Yamami العاليه:al-Aliya الارت:al-Aratt
المعولي:al-Ma'wali المخارق:al-Mukhariq نضله:Nadla الخشني:al-Khushani التغلبي:al-Taghlibi زبيد:Zubayd
الشعيري:al-Sha'iri المخرمي:al-Mukharrimi القتباني:al-Qitbani سخبره:Sakhbara مصرف:Musarrif ازهر:Azhar
شجاع:Shuja' عفير:Ufayr كاسب:Kasib يعمر:Ya'mar الزهراني:al-Zahrani العطاردي:al-Utaridi الغنوي:al-Ghanawi
شراحيل:Sharahil فروخ:Farrukh سبره:Sabra انيسه:Unaysa ابزي:Abza المقري:al-Muqri' سواده:Sawada حثمه:Hathma
الزعفراني:al-Za'farani مضر:Mudar الدولابي:al-Dulabi المقسمي:al-Miqsami الجرشي:al-Jurashi الالهاني:al-Alhani
وهبان:Wahban مدرك:Mudrik القرظي:al-Qurazi لاحق:Lahiq مهاجر:Muhajir الصاغاني:al-Saghani القبطي:al-Qibti
ميناء:Mina' الشريد:al-Sharid اسود:Aswad المليح:al-Malih محصن:Mihsan بديل:Budayl عابس:Abis الثقفيه:al-Thaqafiyya
رفيع:Rufay' حمران:Humran الانطاكي:al-Antaki عبايه:Abaya غزيه:Ghaziyya البهزي:al-Bahzi حطان:Hittan
الحويرث:al-Huwayrith مغول:Mighwal ورقاء:Warqa' السكسكي:al-Saksaki غفله:Ghafala ممطور:Mamtur الحر:al-Hurr
النمري:al-Namari مضرب:Mudarrib رشدين:Rishdin الختلي:al-Khuttali الهباري:al-Habbari الحفري:al-Hafari سواد:Sawad
جحيفه:Juhayfa زهدم:Zahdam المصفي:al-Musaffa المقوم:al-Muqawwim العذري:al-Udhri معدي:Ma'di المرهبي:al-Murhibi
الموذن:al-Mu'adhdhin الطاطري:al-Tatari كرب:Karib الخليل:al-Khalil فراس:Firas الدورقي:al-Dawraqi عايذ:A'idh
لقيط:Laqit جناده:Junada المقداد:al-Miqdad زفر:Zufar الداري:al-Dari صعصعه:Sa'sa'a البطين:al-Batin
المنقري:al-Minqari العرني:al-Urani المهلبي:al-Muhallabi محيريز:Muhayriz بحينه:Buhayna مكرم:Mukram
محبوب:Mahbub هجيمه:Hujayma الاوصابيه:al-Awsabiyya بحير:Bahir السحولي:al-Sahuli حامد:Hamid محرز:Muhriz
الافريقي:al-Ifriqi اليعمري:al-Ya'mari صخر:Sakhr مزاحم:Muzahim طرفه:Tarafa البكايي:al-Bakka'i حنيف:Hunayf
الانباري:al-Anbari بسطام:Bistam الاشيب:al-Ashyab الاخنس:al-Akhnas الاحدب:al-Ahdab رزيق:Ruzayq لبيد:Labid
عزره:Azra كهمس:Kahmas الطيب:al-Tayyib الحمراني:al-Humrani صيفي:Sayfi سحيم:Suhaym الرعيني:al-Ru'ayni
الخزاعيه:al-Khuza'iyya حويطب:Huwaytib مختار:Mukhtar معاذه:Mu'adha معين:Ma'in الازهر:al-Azhar السدي:al-Suddi
السمح:al-Samh جاريه:Jariya التنيسي:al-Tinnisi وردان:Wardan الدوري:al-Duri النحوي:al-Nahwi الخريبي:al-Khuraybi
حيده:Hayda الفرج:al-Faraj التمار:al-Tammar اليحصبي:al-Yahsubi الطاحي:al-Tahi بزيع:Bazi' المعرور:al-Ma'rur
الخثعمي:al-Khath'ami البالسي:al-Balisi المستورد:al-Mustawrid الجذامي:al-Judhami خويلد:Khuwaylid عبثر:Abthar
ماهك:Mahak الاحوص:al-Ahwas الخزاز:al-Khazzaz برقان:Burqan الفرات:al-Furat محذوره:Mahdhura واسع:Wasi'
الاصبهاني:al-Asbahani البزار:al-Bazzar نوفل:Nawfal فلفل:Fulful نافذ:Nafidh امنه:Amina الاشعثي:al-Ash'athi
حزن:Hazn فرقد:Farqad خصيف:Khusayf سلامه:Salama صله:Sila البارقي:al-Bariqi الاسقع:al-Asqa' وراد:Warrad
اصبغ:Asbagh حذافه:Hudhafa الحذافي:al-Hudhafi مقرن:Muqarrin المقرن:al-Muqarrin الفهري:al-Fihri ثعلب:Tha'lab
"""

DICT: dict[str, str] = {}
for pair in (_PAIRS + _PAIRS_2).split():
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
        # "Ubayy ibn Ka'b": as a first name (or a last word) أبي is Ubayy, not the genitive "Abi"
        if t == "ابي" and (i == len(toks) - 1 or (i == 0 and i + 1 < len(toks) and toks[i + 1] in ("بن", "بنت"))):
            out.append("Ubayy")
            i += 1
            continue
        r = DICT.get(t)
        if r is None:
            r, exact = _fallback(t), False
        out.append(r)
        i += 1
    s = " ".join(out)
    if s:
        s = s[0].upper() + s[1:]
    return s, exact


def disambiguators(people: list[dict]) -> dict[str, str]:
    """Display names for narrators who would otherwise share one English name.

    `people`: dicts with id, name_en, generation, death_year, teknonym (Arabic,
    comma-separated) and lineage (Arabic nisbas, comma-separated). Returns
    {id: "Name (qualifier)"} only for ids whose name_en is shared. The
    qualifier is "Companion" or a nisba / kunya that no namesake shares,
    plus the death year when it tells them apart: "Abdullah ibn Umar
    al-Adawi (Companion, d. 73)" vs "Abdullah ibn Umar al-Adawi (al-Umari,
    d. 171)"."""
    groups: dict[str, list[dict]] = {}
    for p in people:
        if p.get("name_en"):
            groups.setdefault(p["name_en"], []).append(p)
    out: dict[str, str] = {}
    for name, group in groups.items():
        if len(group) < 2:
            continue
        name_tokens = {w.lower() for w in name.split()}

        def nisbas(p: dict) -> list[str]:
            vals = [transliterate(x.strip())[0] for x in (p.get("lineage") or "").replace("،", ",").split(",") if x.strip()]
            vals = ["al-" + v[3:] if v.startswith("Al-") else v for v in vals]
            return [v for v in vals if v and v.lower() not in name_tokens]

        def kunyas(p: dict) -> list[str]:
            return [transliterate(x.strip())[0] for x in (p.get("teknonym") or "").replace("،", ",").split(",") if x.strip()]

        all_nisbas = [set(nisbas(p)) for p in group]
        all_kunyas = [set(kunyas(p)) for p in group]
        deaths = [p.get("death_year") for p in group]
        labels = {}
        for k, p in enumerate(group):
            parts = []
            if p.get("generation") == 1 and sum(1 for q in group if q.get("generation") == 1) == 1:
                parts.append("Companion")
            else:
                others_n = set().union(*(s for j, s in enumerate(all_nisbas) if j != k))
                others_k = set().union(*(s for j, s in enumerate(all_kunyas) if j != k))
                uniq_n = [x for x in nisbas(p) if x not in others_n]
                uniq_k = [x for x in kunyas(p) if x not in others_k]
                if uniq_n:
                    parts.append(uniq_n[0])
                elif uniq_k:
                    parts.append(uniq_k[0])
            d = p.get("death_year")
            if d is not None and deaths.count(d) == 1:
                parts.append(f"d. {d}" if d > 0 else f"d. {-d} BH")
            if not parts and p.get("generation"):
                parts.append(f"generation {p['generation']}")
            labels[p["id"]] = f"{name} ({', '.join(parts)})" if parts else name
        counts = {}
        for v in labels.values():
            counts[v] = counts.get(v, 0) + 1
        for pid, v in labels.items():
            out[pid] = v if counts[v] == 1 else f"{v[:-1]}, {pid})" if v.endswith(")") else f"{v} ({pid})"
    return out
