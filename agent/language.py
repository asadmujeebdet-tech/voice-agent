"""Localized summaries use only server-calculated fields, never LLM-written figures."""

WORDS = {
    "en": "Revenue|Spend|Clicks|Impressions|CTR|CPC|Conversions|Conversion rate|Interactions|Active users|Events|Sessions|Key events|Previous|Change|Highest|Lowest|Peak|Unusual days|Unavailable|Insufficient data",
    "ur": "آمدنی|خرچ|کلکس|اشتہار کے مشاہدات|کلک کی شرح|فی کلک لاگت|کنورژنز|کنورژن کی شرح|تعاملات|فعال صارفین|ایونٹس|سیشنز|اہم ایونٹس|پچھلی مدت|تبدیلی|سب سے زیادہ|سب سے کم|عروج|غیر معمولی دن|دستیاب نہیں|ڈیٹا ناکافی ہے",
    "pa": "ਕਮਾਈ|ਖਰਚਾ|ਕਲਿੱਕ|ਇੰਪ੍ਰੈਸ਼ਨ|ਕਲਿੱਕ ਦਰ|ਪ੍ਰਤੀ ਕਲਿੱਕ ਖਰਚਾ|ਤਬਦੀਲੀਆਂ|ਤਬਦੀਲੀ ਦਰ|ਇੰਟਰੈਕਸ਼ਨ|ਸਰਗਰਮ ਵਰਤੋਂਕਾਰ|ਈਵੈਂਟ|ਸੈਸ਼ਨ|ਮੁੱਖ ਈਵੈਂਟ|ਪਿਛਲੀ ਮਿਆਦ|ਫ਼ਰਕ|ਸਭ ਤੋਂ ਵੱਧ|ਸਭ ਤੋਂ ਘੱਟ|ਸਿਖਰ|ਅਸਧਾਰਨ ਦਿਨ|ਉਪਲਬਧ ਨਹੀਂ|ਡਾਟਾ ਘੱਟ ਹੈ",
    "hi": "आय|खर्च|क्लिक|इंप्रेशन|क्लिक दर|प्रति क्लिक खर्च|कन्वर्ज़न|कन्वर्ज़न दर|इंटरैक्शन|सक्रिय उपयोगकर्ता|इवेंट|सत्र|मुख्य इवेंट|पिछली अवधि|बदलाव|अधिकतम|न्यूनतम|शिखर|असामान्य दिन|उपलब्ध नहीं|डेटा अपर्याप्त है",
    "ar": "الإيرادات|الإنفاق|النقرات|مرات الظهور|نسبة النقر|تكلفة النقرة|التحويلات|معدل التحويل|التفاعلات|المستخدمون النشطون|الأحداث|الجلسات|الأحداث الرئيسية|الفترة السابقة|التغيير|الأعلى|الأدنى|الذروة|أيام غير معتادة|غير متاح|بيانات غير كافية",
    "es": "Ingresos|Gasto|Clics|Impresiones|CTR|CPC|Conversiones|Tasa de conversión|Interacciones|Usuarios activos|Eventos|Sesiones|Eventos clave|Anterior|Cambio|Mayor|Menor|Pico|Días atípicos|No disponible|Datos insuficientes",
    "fr": "Revenus|Dépenses|Clics|Impressions|CTR|CPC|Conversions|Taux de conversion|Interactions|Utilisateurs actifs|Événements|Sessions|Événements clés|Précédent|Variation|Maximum|Minimum|Pic|Jours atypiques|Indisponible|Données insuffisantes",
    "de": "Umsatz|Ausgaben|Klicks|Impressionen|CTR|CPC|Conversions|Conversion-Rate|Interaktionen|Aktive Nutzer|Ereignisse|Sitzungen|Schlüsselereignisse|Vorperiode|Änderung|Höchste|Niedrigste|Spitze|Auffällige Tage|Nicht verfügbar|Unzureichende Daten",
}
KEYS = "revenue spend clicks impressions ctr cpc conversions conversion_rate interactions users events sessions key_events previous change high low peak unusual na insufficient".split()


def explain(result):
    p = result["plan"]
    lang = p["language"]
    if lang not in WORDS:
        result["warnings"].append(
            "Summary unavailable in this language. English text fallback."
        )
        lang = "en"
    w = dict(zip(KEYS, WORDS[lang].split("|"), strict=True))
    title = w.get(
        p["metric"],
        {
            "campaigns": "Non-removed campaigns",
            "new_users": "New users",
            "total_users": "Total users",
            "engaged_sessions": "Engaged sessions",
            "engagement_rate": "Engagement rate",
            "ad_requests": "Ad requests",
            "matched_requests": "Matched requests",
            "match_rate": "Match rate",
            "impression_ctr": "Impression CTR",
            "ecpm": "eCPM",
            "ad_load_latency": "Ad load latency",
        }.get(p["metric"], p["metric"]),
    )
    lead = result["ranking"]
    if lead and (p["action"] == "rank" or p["match"] or not result["cards"]):
        item = lead[0]
        title = (
            ("" if p["match"] else w[p["order"]] + " ") + title + " · " + item["name"]
        )
    else:
        item = result["cards"][0]
    if item["value"] == "—":
        return title + " · " + w["na"], lang
    value = item["value"]
    sentence = {
        "en": f"{title} was {value}",
        "ur": f"اس مدت میں {title} {value} تھی",
        "pa": f"ਇਸ ਮਿਆਦ ਵਿੱਚ {title} {value} ਸੀ",
    }
    lines = [
        {
            "en": f"There were {value} non-removed campaigns",
            "ur": f"غیر حذف شدہ مہمات کی تعداد {value} ہے",
            "pa": f"ਨਾ ਹਟਾਈਆਂ ਮੁਹਿੰਮਾਂ ਦੀ ਗਿਣਤੀ {value} ਹੈ",
        }.get(lang, title + " · " + value)
        if p["metric"] == "campaigns"
        else sentence.get(lang, title + " · " + value)
    ]
    if result["comparison"]:
        lines.append(
            w["previous"] + " · " + (item["prior"] if item["prior"] != "—" else w["na"])
        )
        if item["delta"] != "—":
            lines.append(
                w["change"]
                + " · "
                + item["delta"]
                + (" (" + item["change"] + ")" if item["change"] != "—" else "")
            )
    seen = [d for d in result["series"] if d["y"] is not None]
    if p["action"] == "trend" and seen:
        high = max(seen, key=lambda d: d["y"])
        lines.append(w["peak"] + " · " + high["date"] + " · " + high["value"])
    if p["action"] == "anomaly":
        count = sum(x["flag"] is True for x in seen)
        lines.append(
            w["unusual"]
            + " · "
            + (
                str(count)
                if any(x["flag"] is not None for x in seen)
                else w["insufficient"]
            )
        )
    if any("Today is incomplete" in warning for warning in result.get("warnings", [])):
        fetched = result.get("fetched", "unknown UTC time")
        freshness = {
            "en": f"Today is incomplete. Data fetched at {fetched} UTC.",
            "ur": f"آج کا ڈیٹا نامکمل ہے۔ ڈیٹا {fetched} UTC پر حاصل کیا گیا۔",
            "pa": f"ਅੱਜ ਦਾ ਡਾਟਾ ਅਧੂਰਾ ਹੈ। ਡਾਟਾ {fetched} UTC 'ਤੇ ਲਿਆ ਗਿਆ।",
        }
        lines.append(freshness.get(lang, freshness["en"]))
    end = {"ur": "۔", "pa": "।", "hi": "।"}.get(lang, ".")
    return (end + " ").join(lines) + end, lang
