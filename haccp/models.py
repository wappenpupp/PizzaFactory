"""HACCP működési nyilvántartások (online kitölthető lapok).

Minden bejegyzés egy céghez tartozik, vagy – ha a cég üres – a közös
területekhez (közös gyártótér 017/018/028, raktárak, átvevő, mosogató,
öltözők stb.). A cégéhez kötött felhasználó a saját cége és a közös
területek bejegyzéseit látja és rögzíti.

A bejegyzéseket a felületen csak létrehozni lehet; javítani a vezető tud az
adminban, hogy a napló visszakövethető maradjon.
"""

import datetime
from decimal import Decimal

from django.conf import settings
from django.db import models

from core.models import Company, Equipment, Ingredient, Product, Room


class Frequency(models.TextChoices):
    DAILY = "daily", "naponta"
    SHIFT = "shift", "műszakonként / használat után"
    WEEKLY = "weekly", "hetente"
    MONTHLY = "monthly", "havonta"
    QUARTERLY = "quarterly", "negyedévente"
    YEARLY = "yearly", "évente"


def today():
    from django.utils import timezone
    return timezone.localdate()


def now_time():
    from django.utils import timezone
    return timezone.localtime().time().replace(second=0, microsecond=0)


def company_fk(related_name):
    return models.ForeignKey(Company, on_delete=models.PROTECT, null=True, blank=True, related_name=related_name,
                             verbose_name="cég / terület", help_text="üres = közös terület")


# --------------------------------------------------------------------------- törzsadatok


class MonitoredUnit(models.Model):
    """Mérési pont: hűtő, fagyasztó, sokkoló, kelesztő, raktár – hőmérséklet-határokkal."""

    class Kind(models.TextChoices):
        CHILLER = "chiller", "hűtő / hűtőkamra"
        FREEZER = "freezer", "fagyasztó"
        BLAST = "blast", "sokkoló"
        PROOFER = "proofer", "kelesztő / retarder"
        DRY = "dry", "szárazáru raktár"
        HOT = "hot", "melegen tartó"

    company = company_fk("haccp_units")
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="helyiség")
    name = models.CharField("megnevezés", max_length=120)
    kind = models.CharField("típus", max_length=10, choices=Kind.choices, default=Kind.CHILLER)
    min_c = models.DecimalField("min °C", max_digits=5, decimal_places=1, null=True, blank=True)
    max_c = models.DecimalField("max °C", max_digits=5, decimal_places=1, null=True, blank=True)
    checks_per_day = models.PositiveSmallIntegerField("mérés / nap", default=2)
    active = models.BooleanField("használatban", default=True)

    class Meta:
        verbose_name = "mérési pont (hűtő, fagyasztó…)"
        verbose_name_plural = "mérési pontok (hűtők, fagyasztók…)"
        ordering = ["room__code", "name"]

    def __str__(self):
        room = f"{self.room.code} " if self.room_id else ""
        return f"{room}{self.name}"

    @property
    def limits(self):
        lo = f"{self.min_c:g}" if self.min_c is not None else ""
        hi = f"{self.max_c:g}" if self.max_c is not None else ""
        if lo and hi:
            return f"{lo} … {hi} °C"
        if hi:
            return f"≤ {hi} °C"
        if lo:
            return f"≥ {lo} °C"
        return "–"

    def in_limits(self, value):
        if value is None:
            return True
        if self.min_c is not None and value < self.min_c:
            return False
        if self.max_c is not None and value > self.max_c:
            return False
        return True


class CleaningTask(models.Model):
    """Takarítási-fertőtlenítési terv egy sora."""

    company = company_fk("haccp_cleaning_tasks")
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="helyiség")
    area = models.CharField("felület / eszköz", max_length=150)
    frequency = models.CharField("gyakoriság", max_length=10, choices=Frequency.choices, default=Frequency.DAILY)
    method = models.CharField("módszer", max_length=250, blank=True)
    chemical = models.CharField("szer", max_length=120, blank=True)
    position = models.PositiveSmallIntegerField("sorrend", default=0)
    active = models.BooleanField("aktív", default=True)

    class Meta:
        verbose_name = "takarítási feladat"
        verbose_name_plural = "takarítási-fertőtlenítési terv"
        ordering = ["room__code", "position", "area"]

    def __str__(self):
        room = f"{self.room.code} " if self.room_id else ""
        return f"{room}{self.area} ({self.get_frequency_display()})"


class CriticalLimit(models.Model):
    """Szerkeszthető határérték: CCP folyamatok (hőkezelés, hűtés, fagyasztás), áruátvételi
    kategóriák, hőmérő-tűrés. Újat bármikor fel lehet venni az adminban."""

    class Kind(models.TextChoices):
        HEAT = "heat", "hőkezelés (min. maghő)"
        COOL = "cool", "visszahűtés / fagyasztás (max. záró maghő, max. idő)"
        RECEIVING = "receiving", "áruátvétel (átvételi hőmérséklet)"
        CALIBRATION = "calibration", "hőmérő ellenőrzés (± tűrés)"

    kind = models.CharField("típus", max_length=12, choices=Kind.choices)
    name = models.CharField("megnevezés", max_length=120)
    company = company_fk("haccp_limits")
    min_c = models.DecimalField("min °C", max_digits=5, decimal_places=1, null=True, blank=True,
                                help_text="hőkezelés: legalább ennyi maghő; átvétel: legalább ennyi")
    max_c = models.DecimalField("max °C", max_digits=5, decimal_places=1, null=True, blank=True,
                                help_text="hűtés/átvétel: legfeljebb ennyi; hőmérőnél a megengedett ± eltérés")
    max_minutes = models.PositiveSmallIntegerField("max. idő (perc)", null=True, blank=True,
                                                   help_text="hűtésnél / fagyasztásnál")
    position = models.PositiveSmallIntegerField("sorrend", default=0)
    active = models.BooleanField("aktív", default=True)

    class Meta:
        verbose_name = "határérték"
        verbose_name_plural = "határértékek (CCP, átvétel, hőmérő)"
        ordering = ["kind", "position", "name"]

    def __str__(self):
        return f"{self.name} ({self.describe()})"

    def describe(self):
        if self.kind == "heat":
            return f"≥ {self.min_c:g} °C" if self.min_c is not None else "–"
        if self.kind == "calibration":
            return f"± {self.max_c:g} °C" if self.max_c is not None else "–"
        parts = []
        if self.min_c is not None:
            parts.append(f"≥ {self.min_c:g} °C")
        if self.max_c is not None:
            parts.append(f"≤ {self.max_c:g} °C")
        if self.max_minutes:
            parts.append(f"{self.max_minutes} percen belül")
        return ", ".join(parts) or "nincs hőmérséklet-határ"

    def passes(self, value=None, minutes=None):
        if self.kind == "calibration":
            return value is None or self.max_c is None or abs(value) <= self.max_c
        if value is not None:
            if self.min_c is not None and value < self.min_c:
                return False
            if self.max_c is not None and value > self.max_c:
                return False
        if self.max_minutes and minutes is not None and minutes > self.max_minutes:
            return False
        return True


# --------------------------------------------------------------------------- naplók


class LogBase(models.Model):
    date = models.DateField("dátum", default=today)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    editable=False, related_name="+", verbose_name="rögzítette")
    created_at = models.DateTimeField("rögzítve", auto_now_add=True)

    class Meta:
        abstract = True
        ordering = ["-date", "-created_at"]

    @property
    def is_ok(self):
        return getattr(self, "ok", True)


class TemperatureReading(LogBase):
    company = company_fk("+")
    unit = models.ForeignKey(MonitoredUnit, on_delete=models.PROTECT, related_name="readings", verbose_name="mérési pont")
    time = models.TimeField("időpont", default=now_time)
    value_c = models.DecimalField("mért °C", max_digits=5, decimal_places=1)
    ok = models.BooleanField("határértéken belül", default=True, editable=False)
    corrective_action = models.CharField("helyesbítő intézkedés", max_length=250, blank=True,
                                         help_text="kötelező, ha az érték a határon kívül van")

    list_fields = ["date", "time", "unit", "value_c", "ok", "corrective_action"]

    class Meta(LogBase.Meta):
        verbose_name = "hőmérséklet mérés"
        verbose_name_plural = "hőmérséklet-napló"

    def compute_ok(self):
        return self.unit.in_limits(self.value_c)

    def save(self, *args, **kwargs):
        self.ok = self.compute_ok()
        if self.company_id is None:
            self.company_id = self.unit.company_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} {self.unit}: {self.value_c} °C"


class CleaningRecord(LogBase):
    company = company_fk("+")
    task = models.ForeignKey(CleaningTask, on_delete=models.PROTECT, related_name="records", verbose_name="feladat")
    done = models.BooleanField("elvégezve", default=True)
    notes = models.CharField("megjegyzés / eltérés", max_length=250, blank=True)

    list_fields = ["date", "task", "done", "notes"]

    class Meta(LogBase.Meta):
        verbose_name = "takarítás"
        verbose_name_plural = "takarítási-fertőtlenítési napló"

    @property
    def ok(self):
        return self.done

    def save(self, *args, **kwargs):
        if self.company_id is None:
            self.company_id = self.task.company_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} {self.task}"


class ReceivingRecord(LogBase):
    company = company_fk("+")
    supplier = models.CharField("szállító", max_length=150)
    item = models.CharField("termék / alapanyag", max_length=150)
    ingredient = models.ForeignKey(Ingredient, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="alapanyag (törzs)")
    quantity = models.CharField("mennyiség", max_length=40, blank=True)
    lot = models.CharField("tételszám / LOT", max_length=60, blank=True)
    best_before = models.DateField("min. megőrzés / fogy. határidő", null=True, blank=True)
    category = models.ForeignKey(CriticalLimit, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
                                 verbose_name="áru kategória (határérték)",
                                 limit_choices_to={"kind": "receiving", "active": True})
    temperature_c = models.DecimalField("átvételi °C", max_digits=5, decimal_places=1, null=True, blank=True)
    packaging_ok = models.BooleanField("csomagolás, jelölés rendben", default=True)
    documents_ok = models.BooleanField("szállítólevél / számla rendben", default=True)
    accepted = models.BooleanField("átvéve", default=True)
    corrective_action = models.CharField("eltérés / intézkedés", max_length=250, blank=True)

    list_fields = ["date", "supplier", "item", "lot", "best_before", "category", "temperature_c", "accepted",
                   "corrective_action"]

    class Meta(LogBase.Meta):
        verbose_name = "áruátvétel"
        verbose_name_plural = "áruátvételi napló"

    @property
    def ok(self):
        return self.compute_ok()

    def compute_ok(self):
        temp_ok = self.category.passes(self.temperature_c) if self.category_id else True
        return temp_ok and self.accepted and self.packaging_ok and self.documents_ok

    def __str__(self):
        return f"{self.date} {self.supplier} – {self.item}"


class HeatTreatmentRecord(LogBase):
    """CCP – sütés / főzés maghőmérséklete."""

    company = company_fk("+")
    process = models.ForeignKey(CriticalLimit, on_delete=models.PROTECT, verbose_name="folyamat (határérték)",
                                limit_choices_to={"kind": "heat", "active": True}, related_name="+")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="termék")
    product_text = models.CharField("termék (ha nincs a listában)", max_length=150, blank=True)
    batch_code = models.CharField("tételszám", max_length=40, blank=True)
    oven_temp_c = models.DecimalField("sütő / főző °C", max_digits=5, decimal_places=1, null=True, blank=True)
    duration_min = models.PositiveSmallIntegerField("idő (perc)", null=True, blank=True)
    core_temp_c = models.DecimalField("maghőmérséklet °C", max_digits=5, decimal_places=1)
    ok = models.BooleanField("megfelelt", default=True, editable=False)
    corrective_action = models.CharField("helyesbítő intézkedés", max_length=250, blank=True)

    list_fields = ["date", "process", "product", "product_text", "batch_code", "core_temp_c", "ok", "corrective_action"]

    class Meta(LogBase.Meta):
        verbose_name = "hőkezelés (CCP)"
        verbose_name_plural = "hőkezelési napló (CCP)"

    def compute_ok(self):
        return self.process.passes(self.core_temp_c)

    def save(self, *args, **kwargs):
        self.ok = self.compute_ok()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} {self.product or self.product_text}: {self.core_temp_c} °C"


class CoolingRecord(LogBase):
    """CCP – visszahűtés sokkolóban, illetve fagyasztás."""

    company = company_fk("+")
    mode = models.ForeignKey(CriticalLimit, on_delete=models.PROTECT, verbose_name="mód (határérték)",
                             limit_choices_to={"kind": "cool", "active": True}, related_name="+")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="termék")
    product_text = models.CharField("termék (ha nincs a listában)", max_length=150, blank=True)
    batch_code = models.CharField("tételszám", max_length=40, blank=True)
    start_time = models.TimeField("kezdés")
    start_temp_c = models.DecimalField("kezdő °C", max_digits=5, decimal_places=1)
    end_time = models.TimeField("befejezés")
    end_temp_c = models.DecimalField("záró maghő °C", max_digits=5, decimal_places=1)
    ok = models.BooleanField("megfelelt", default=True, editable=False)
    corrective_action = models.CharField("helyesbítő intézkedés", max_length=250, blank=True)

    list_fields = ["date", "mode", "product", "product_text", "batch_code", "start_time", "end_time", "end_temp_c", "ok",
                   "corrective_action"]

    class Meta(LogBase.Meta):
        verbose_name = "hűtés / fagyasztás (CCP)"
        verbose_name_plural = "visszahűtési, fagyasztási napló (CCP)"

    @property
    def minutes(self):
        a = datetime.datetime.combine(self.date, self.start_time)
        b = datetime.datetime.combine(self.date, self.end_time)
        if b < a:
            b += datetime.timedelta(days=1)
        return int((b - a).total_seconds() // 60)

    def compute_ok(self):
        return self.mode.passes(self.end_temp_c, self.minutes)

    def save(self, *args, **kwargs):
        self.ok = self.compute_ok()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} {self.product or self.product_text} {self.mode.name}"


class TraceRecord(LogBase):
    """Gyártási tétel – nyomonkövetés (melyik alapanyag-tételből, mi készült, kinek ment)."""

    company = company_fk("+")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="termék")
    product_text = models.CharField("termék (ha nincs a listában)", max_length=150, blank=True)
    batch_code = models.CharField("tételszám", max_length=40, help_text="javaslat: ÉÉHHNN-termékkód, pl. 261212-PIZ")
    quantity = models.CharField("mennyiség", max_length=40)
    ingredient_lots = models.TextField("felhasznált alapanyag-tételek", blank=True,
                                       help_text="pl. liszt Mantler700 LOT 12345, mozzarella LOT 778 …")
    best_before = models.DateField("min. megőrzés / fogy. határidő", null=True, blank=True)
    frozen = models.BooleanField("fagyasztott termék", default=False)
    recipient = models.CharField("kinek ment", max_length=150, blank=True, help_text="pl. Zsigmond Terasz, Baji bolt")

    list_fields = ["date", "product", "product_text", "batch_code", "quantity", "best_before", "frozen", "recipient"]

    class Meta(LogBase.Meta):
        verbose_name = "gyártási tétel"
        verbose_name_plural = "nyomonkövetési (gyártási tétel) napló"

    def __str__(self):
        return f"{self.date} {self.batch_code}"


class PestCheck(LogBase):
    class Kind(models.TextChoices):
        OWN = "own", "saját ellenőrzés"
        CONTRACTOR = "contractor", "szerződött kártevőirtó"

    company = company_fk("+")
    kind = models.CharField("típus", max_length=12, choices=Kind.choices, default=Kind.OWN)
    location = models.CharField("helyszín / csalétekállomások", max_length=150, default="teljes üzem")
    activity_found = models.BooleanField("kártevő nyoma észlelve", default=False)
    description = models.CharField("megállapítás", max_length=250, blank=True)
    corrective_action = models.CharField("intézkedés", max_length=250, blank=True)
    provider = models.CharField("szolgáltató / ellenőrző", max_length=120, blank=True)

    list_fields = ["date", "kind", "location", "activity_found", "description", "corrective_action", "provider"]

    class Meta(LogBase.Meta):
        verbose_name = "kártevő-ellenőrzés"
        verbose_name_plural = "kártevőirtási napló"

    @property
    def ok(self):
        return not self.activity_found or bool(self.corrective_action)


class TrainingRecord(LogBase):
    company = company_fk("+")
    employees = models.TextField("résztvevők", help_text="nevek, soronként")
    topic = models.CharField("téma", max_length=200, default="HACCP, higiénia, allergének – éves oktatás")
    trainer = models.CharField("oktató", max_length=120, blank=True)
    valid_until = models.DateField("érvényes eddig", null=True, blank=True)

    list_fields = ["date", "topic", "employees", "trainer", "valid_until"]

    class Meta(LogBase.Meta):
        verbose_name = "oktatás"
        verbose_name_plural = "oktatási napló"


class HealthRecord(LogBase):
    class Kind(models.TextChoices):
        FITNESS = "fitness", "munkaköri egészségügyi alkalmasság"
        DECLARATION = "declaration", "egészségi nyilatkozat (munkába álláskor)"
        RETURN = "return", "nyilatkozat betegség után"

    company = company_fk("+")
    employee = models.CharField("munkatárs", max_length=120)
    kind = models.CharField("típus", max_length=12, choices=Kind.choices, default=Kind.FITNESS)
    fit = models.BooleanField("alkalmas", default=True)
    valid_until = models.DateField("érvényes eddig", null=True, blank=True)
    notes = models.CharField("megjegyzés", max_length=250, blank=True)

    list_fields = ["date", "employee", "kind", "fit", "valid_until", "notes"]

    class Meta(LogBase.Meta):
        verbose_name = "egészségügyi alkalmasság"
        verbose_name_plural = "egészségügyi nyilvántartás"

    @property
    def ok(self):
        return self.fit


class CalibrationRecord(LogBase):
    company = company_fk("+")
    thermometer = models.CharField("hőmérő", max_length=120)
    method = models.CharField("módszer", max_length=60, default="olvadó jég (0 °C)")
    reference_c = models.DecimalField("referencia °C", max_digits=5, decimal_places=1, default=0)
    measured_c = models.DecimalField("mért °C", max_digits=5, decimal_places=1)
    tolerance = models.ForeignKey(CriticalLimit, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
                                  verbose_name="tűrés", limit_choices_to={"kind": "calibration", "active": True},
                                  help_text="üresen ±1 °C")
    ok = models.BooleanField("megfelelt", default=True, editable=False)
    corrective_action = models.CharField("intézkedés", max_length=250, blank=True)

    list_fields = ["date", "thermometer", "method", "reference_c", "measured_c", "ok", "corrective_action"]

    class Meta(LogBase.Meta):
        verbose_name = "hőmérő kalibrálás"
        verbose_name_plural = "hőmérő-ellenőrzési napló"

    def compute_ok(self):
        diff = self.measured_c - self.reference_c
        return self.tolerance.passes(diff) if self.tolerance_id else abs(diff) <= 1

    def save(self, *args, **kwargs):
        self.ok = self.compute_ok()
        super().save(*args, **kwargs)


class MaintenanceRecord(LogBase):
    company = company_fk("+")
    equipment = models.ForeignKey(Equipment, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="gép / eszköz")
    equipment_text = models.CharField("gép (ha nincs a listában)", max_length=150, blank=True)
    issue = models.CharField("hiba / karbantartás", max_length=250)
    action = models.CharField("elvégzett munka", max_length=250, blank=True)
    done = models.BooleanField("lezárva", default=False)
    food_safety_cleared = models.BooleanField("utána takarítva, visszaadva gyártásra", default=False)

    list_fields = ["date", "equipment", "equipment_text", "issue", "action", "done", "food_safety_cleared"]

    class Meta(LogBase.Meta):
        verbose_name = "karbantartás"
        verbose_name_plural = "karbantartási napló"

    @property
    def ok(self):
        return self.done and self.food_safety_cleared


class WasteRecord(LogBase):
    class Kind(models.TextChoices):
        FOOD = "food", "élelmiszer-hulladék / melléktermék"
        OIL = "oil", "használt sütőolaj"
        PACKAGING = "packaging", "csomagolóanyag"
        MUNICIPAL = "municipal", "kommunális"

    company = company_fk("+")
    kind = models.CharField("fajta", max_length=10, choices=Kind.choices, default=Kind.FOOD)
    quantity = models.CharField("mennyiség", max_length=40)
    carrier = models.CharField("elszállító", max_length=150, blank=True)
    document = models.CharField("bizonylat szám", max_length=60, blank=True)

    list_fields = ["date", "kind", "quantity", "carrier", "document"]

    class Meta(LogBase.Meta):
        verbose_name = "hulladék elszállítás"
        verbose_name_plural = "hulladék-nyilvántartás"


class NonConformity(LogBase):
    class Kind(models.TextChoices):
        DEVIATION = "deviation", "belső eltérés"
        COMPLAINT = "complaint", "vevői panasz"
        SUPPLIER = "supplier", "beszállítói reklamáció"
        RECALL = "recall", "termékvisszahívás / kivonás"
        ALLERGEN = "allergen", "allergén-incidens"

    company = company_fk("+")
    kind = models.CharField("típus", max_length=10, choices=Kind.choices, default=Kind.DEVIATION)
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="érintett termék")
    batch_code = models.CharField("tételszám", max_length=40, blank=True)
    description = models.TextField("leírás")
    action = models.TextField("helyesbítő / megelőző intézkedés", blank=True)
    closed = models.BooleanField("lezárva", default=False)
    closed_on = models.DateField("lezárás dátuma", null=True, blank=True)

    list_fields = ["date", "kind", "product", "batch_code", "description", "action", "closed"]

    class Meta(LogBase.Meta):
        verbose_name = "eltérés / panasz"
        verbose_name_plural = "eltérések, panaszok, visszahívások"

    @property
    def ok(self):
        return self.closed


class Verification(LogBase):
    class Kind(models.TextChoices):
        WEEKLY = "weekly", "heti vezetői ellenőrzés"
        MONTHLY = "monthly", "havi HACCP felülvizsgálat"
        YEARLY = "yearly", "éves HACCP felülvizsgálat"
        WATER = "water", "ivóvíz vizsgálat"
        SWAB = "swab", "tamponos / mikrobiológiai vizsgálat"
        PRODUCT_LAB = "lab", "termék laborvizsgálat"
        MOCK_RECALL = "recall", "nyomonkövetési próba (visszahívás gyakorlat)"

    company = company_fk("+")
    kind = models.CharField("típus", max_length=10, choices=Kind.choices)
    checked = models.TextField("mit ellenőriztünk", blank=True,
                               help_text="pl. naplók kitöltése, hőmérséklet-eltérések, takarítás, személyi higiénia")
    result_ok = models.BooleanField("megfelelő", default=True)
    findings = models.TextField("megállapítások / intézkedések", blank=True)

    list_fields = ["date", "kind", "result_ok", "checked", "findings"]

    class Meta(LogBase.Meta):
        verbose_name = "ellenőrzés / felülvizsgálat"
        verbose_name_plural = "ellenőrzések, felülvizsgálatok"

    @property
    def ok(self):
        return self.result_ok


# --------------------------------------------------------------------------- saját nyilvántartások


class CustomLog(models.Model):
    """Adminban felvehető új nyilvántartás-típus, tetszőleges mezőkkel (pl. olajcsere, fritőz,
    allergénváltás, tésztagép ellenőrzés). Kód módosítása nélkül bővíthető."""

    class Period(models.TextChoices):
        EVENT = "event", "eseményenként"
        DAY = "day", "naponta"
        WEEK = "week", "hetente"
        MONTH = "month", "havonta"
        QUARTER = "quarter", "negyedévente"
        YEAR = "year", "évente"

    name = models.CharField("megnevezés", max_length=120)
    company = company_fk("haccp_custom_logs")
    period = models.CharField("gyakoriság", max_length=8, choices=Period.choices, default=Period.EVENT)
    times_per_period = models.PositiveSmallIntegerField("hányszor az időszakban", default=1,
                                                        help_text="pl. naponta 2× → 2")
    group = models.CharField("csoport", max_length=60, default="Saját nyilvántartások")
    description = models.TextField("leírás / utasítás", blank=True, help_text="az űrlap tetején jelenik meg")
    position = models.PositiveSmallIntegerField("sorrend", default=0)
    active = models.BooleanField("aktív", default=True)

    class Meta:
        verbose_name = "saját nyilvántartás típus"
        verbose_name_plural = "saját nyilvántartás típusok (bővítés)"
        ordering = ["group", "position", "name"]

    def __str__(self):
        return self.name


class CustomField(models.Model):
    class Kind(models.TextChoices):
        TEXT = "text", "szöveg"
        LONGTEXT = "longtext", "hosszú szöveg"
        NUMBER = "number", "szám"
        TEMP = "temp", "hőmérséklet °C"
        BOOL = "bool", "igen / nem (pipa)"
        DATE = "date", "dátum"
        TIME = "time", "időpont"
        CHOICE = "choice", "választólista"
        PRODUCT = "product", "termék (CRM terméklista)"
        INGREDIENT = "ingredient", "alapanyag (CRM alapanyag-lista)"
        EQUIPMENT = "equipment", "gép / eszköz (CRM)"
        ROOM = "room", "helyiség (CRM)"

    log = models.ForeignKey(CustomLog, on_delete=models.CASCADE, related_name="fields", verbose_name="nyilvántartás")
    label = models.CharField("mező neve", max_length=120)
    kind = models.CharField("típus", max_length=10, choices=Kind.choices, default=Kind.TEXT)
    required = models.BooleanField("kötelező", default=False)
    choices = models.TextField("választható értékek", blank=True, help_text="választólistánál soronként egy")
    min_value = models.DecimalField("min. határérték", max_digits=9, decimal_places=2, null=True, blank=True)
    max_value = models.DecimalField("max. határérték", max_digits=9, decimal_places=2, null=True, blank=True)
    ok_value = models.BooleanField("pipánál ez a megfelelő érték", default=True,
                                   help_text="pl. „hibát talált?” mezőnél vedd ki a pipát")
    help_text = models.CharField("súgó", max_length=200, blank=True)
    position = models.PositiveSmallIntegerField("sorrend", default=0)

    class Meta:
        verbose_name = "mező"
        verbose_name_plural = "mezők"
        ordering = ["position", "id"]

    def __str__(self):
        return self.label

    @property
    def key(self):
        return f"f{self.pk}"

    def passes(self, value):
        """Határérték: szám/hőmérséklet min–max, pipa a megfelelő értékre."""
        if value in (None, ""):
            return True
        if self.kind in ("number", "temp"):
            v = Decimal(str(value))
            if self.min_value is not None and v < self.min_value:
                return False
            if self.max_value is not None and v > self.max_value:
                return False
        if self.kind == "bool":
            return bool(value) == self.ok_value
        return True

    @property
    def limits(self):
        if self.kind == "bool":
            return "megfelelő: " + ("igen" if self.ok_value else "nem")
        lo = f"{self.min_value:g}" if self.min_value is not None else ""
        hi = f"{self.max_value:g}" if self.max_value is not None else ""
        if lo and hi:
            return f"{lo} … {hi}"
        return f"≥ {lo}" if lo else f"≤ {hi}" if hi else ""


class CustomEntry(LogBase):
    log = models.ForeignKey(CustomLog, on_delete=models.PROTECT, related_name="entries", verbose_name="nyilvántartás")
    company = company_fk("+")
    values = models.JSONField("értékek", default=dict)
    ok = models.BooleanField("megfelelt", default=True)
    corrective_action = models.CharField("helyesbítő intézkedés", max_length=250, blank=True)

    class Meta(LogBase.Meta):
        verbose_name = "saját nyilvántartás bejegyzés"
        verbose_name_plural = "saját nyilvántartás bejegyzések"

    def __str__(self):
        return f"{self.date} {self.log}"
