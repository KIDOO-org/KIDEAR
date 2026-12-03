"""1000 مجال = 50 حقلًا معرفيًا × 20 زاوية (facet). كل مجال له استعلام عربي وآخر إنجليزي للزاحف."""
FIELDS = """الطب|Medicine
الصيدلة|Pharmacology
الصحة العامة|Public health
التغذية|Nutrition
علم النفس|Psychology
الفيزياء|Physics
الكيمياء|Chemistry
الأحياء|Biology
الرياضيات|Mathematics
الفلك|Astronomy
علوم الأرض|Geology
البيئة|Ecology
الزراعة|Agriculture
الطب البيطري|Veterinary medicine
الهندسة المدنية|Civil engineering
الهندسة الكهربائية|Electrical engineering
الهندسة الميكانيكية|Mechanical engineering
الطاقة|Energy
البرمجة|Computer programming
الذكاء الاصطناعي|Artificial intelligence
الأمن السيبراني|Computer security
الشبكات|Computer networking
قواعد البيانات|Databases
الاتصالات|Telecommunications
الروبوتات|Robotics
القانون|Law
السياسة|Politics
الاقتصاد|Economics
المحاسبة|Accounting
التسويق|Marketing
الإدارة|Management
ريادة الأعمال|Entrepreneurship
المالية|Finance
التعليم|Education
اللغويات|Linguistics
الأدب|Literature
الفلسفة|Philosophy
التاريخ|History
الجغرافيا|Geography
علم الاجتماع|Sociology
الصحافة|Journalism
السينما|Cinema
الموسيقى|Music
الفنون التشكيلية|Visual arts
العمارة|Architecture
الرياضة|Sports
الطبخ|Cooking
السياحة|Tourism
النقل|Transport
الدراسات الدينية|Religious studies""".strip().splitlines()

FACETS = [  # (مفتاح, اسم عربي, قالب عربي, قالب إنجليزي)
 ("history","التاريخ","تاريخ {a}","history of {e}"), ("intro","المدخل","مقدمة في {a}","introduction to {e}"),
 ("terms","المصطلحات","مصطلحات {a}","glossary of {e} terms"), ("careers","المهن","وظائف {a}","{e} careers"),
 ("research","الأبحاث","أبحاث {a}","{e} research"), ("tools","الأدوات","أدوات {a}","{e} tools"),
 ("law","القوانين","قانون {a}","{e} law"), ("ethics","الأخلاقيات","أخلاقيات {a}","{e} ethics"),
 ("education","التعليم","تعليم {a}","{e} education"), ("people","الأعلام","أعلام {a}","notable people in {e}"),
 ("orgs","المنظمات","منظمات {a}","{e} organizations"), ("awards","الجوائز","جوائز {a}","{e} awards"),
 ("books","الكتب","كتب {a}","books about {e}"), ("tech","التقنيات","تقنيات {a}","{e} technology"),
 ("economy","الاقتصاد","اقتصاد {a}","economics of {e}"), ("problems","المشكلات","مشكلات {a}","problems in {e}"),
 ("future","المستقبل","مستقبل {a}","future of {e}"), ("tunisia","تونس","{a} في تونس","{e} in Tunisia"),
 ("arab","العالم العربي","{a} في العالم العربي","{e} in the Arab world"), ("recent","المستجدات","مستجدات {a}","recent developments in {e}"),
]

def build():
    out = []
    for line in FIELDS:
        a, e = line.split("|")
        slug = e.lower().replace(" ", "-")
        for fk, fl, ta, te in FACETS:
            out.append({"key": f"{slug}.{fk}", "label": f"{a} · {fl}", "ar_q": ta.format(a=a), "en_q": te.format(e=e)})
    return out

DOMAINS = build()
if __name__ == "__main__":
    print(len(FIELDS), "حقلا ×", len(FACETS), "=", len(DOMAINS), "مجال"); print(DOMAINS[0]); print(DOMAINS[-1])
