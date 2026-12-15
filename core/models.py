"""PizzaFactory belső rendszer – alap adatmodell.

Két cég dolgozik ugyanabban a bajai csarnokban (Pizza-Lab Kft és Sebaj),
ezért szinte minden törzsadat egy céghez tartozik, a közös dolgok
(helyiségek, rezsi) pedig felosztási kulccsal oszthatók szét.
"""

from decimal import Decimal

from django.db import models


class Company(models.Model):
    name = models.CharField("név", max_length=120, unique=True)
    short_name = models.CharField("rövid név", max_length=40, unique=True)
    legal_name = models.CharField("cégnév", max_length=200, blank=True)
    notes = models.TextField("megjegyzés", blank=True)

    class Meta:
        verbose_name = "cég"
        verbose_name_plural = "cégek"
        ordering = ["name"]

    def __str__(self):
        return self.short_name


class SalesChannel(models.Model):
    """Ahová a termék megy: saját étterem, bolt, piac, viszonteladó."""

    class Kind(models.TextChoices):
        RESTAURANT = "restaurant", "saját étterem"
        SHOP = "shop", "saját bolt"
        MARKET = "market", "piac"
        RESELLER = "reseller", "viszonteladó / bolt"
        DELIVERY = "delivery", "kiszállítás"
        OTHER = "other", "egyéb"

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="channels", verbose_name="cég")
    name = models.CharField("név", max_length=120)
    kind = models.CharField("típus", max_length=20, choices=Kind.choices, default=Kind.OTHER)
    contact = models.CharField("kapcsolattartó", max_length=200, blank=True)
    address = models.CharField("cím", max_length=250, blank=True)
    active = models.BooleanField("aktív", default=True)

    class Meta:
        verbose_name = "értékesítési csatorna / vevő"
        verbose_name_plural = "értékesítési csatornák / vevők"
        ordering = ["company", "name"]
        unique_together = [("company", "name")]

    def __str__(self):
        return f"{self.name} ({self.company})"


class ProductCategory(models.Model):
    name = models.CharField("név", max_length=80, unique=True)

    class Meta:
        verbose_name = "termékkategória"
        verbose_name_plural = "termékkategóriák"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="products", verbose_name="gyártó cég")
    name = models.CharField("név", max_length=150)
    category = models.ForeignKey(ProductCategory, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="kategória")
    unit = models.CharField("kiszerelés", max_length=40, blank=True, help_text="pl. 1 kg, 750 g, db")
    net_price = models.DecimalField("alap nettó ár (Ft)", max_digits=10, decimal_places=2, null=True, blank=True)
    vat_rate = models.DecimalField("ÁFA %", max_digits=4, decimal_places=1, default=Decimal("18.0"))
    active = models.BooleanField("aktív", default=True)
    notes = models.TextField("megjegyzés", blank=True)

    class Meta:
        verbose_name = "termék"
        verbose_name_plural = "termékek"
        ordering = ["company", "category__name", "name"]
        unique_together = [("company", "name")]

    def __str__(self):
        if self.unit and self.unit.replace(" ", "") not in self.name.replace(" ", ""):
            return f"{self.name} {self.unit}"
        return self.name

    @property
    def material_cost(self):
        """Egy darabra jutó alapanyagköltség a hozzárendelt receptúra alapján (Ft)."""
        recipe = self.recipes.first()
        return recipe.cost_per_piece if recipe else None


class ChannelPrice(models.Model):
    """Csatornánként eltérő ár (pl. piac vs. bolt)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="channel_prices", verbose_name="termék")
    channel = models.ForeignKey(SalesChannel, on_delete=models.CASCADE, related_name="prices", verbose_name="csatorna")
    net_price = models.DecimalField("nettó ár (Ft)", max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = "csatorna ár"
        verbose_name_plural = "csatorna árak"
        unique_together = [("product", "channel")]

    def __str__(self):
        return f"{self.product} @ {self.channel.name}: {self.net_price} Ft"


class Ingredient(models.Model):
    class Unit(models.TextChoices):
        KG = "kg", "kg"
        L = "l", "liter"
        PCS = "db", "db"

    company = models.ForeignKey(Company, on_delete=models.PROTECT, null=True, blank=True, related_name="ingredients",
                                verbose_name="cég", help_text="üres = közös")
    category = models.CharField("csoport", max_length=60, blank=True)
    name = models.CharField("név", max_length=150)
    unit = models.CharField("egység", max_length=5, choices=Unit.choices, default=Unit.KG)
    unit_price = models.DecimalField("nettó egységár (Ft)", max_digits=10, decimal_places=2, default=0)
    supplier = models.CharField("beszállító", max_length=150, blank=True)
    package = models.CharField("kiszerelés", max_length=40, blank=True)
    out_of_stock = models.BooleanField("hiány", default=False)
    allergens = models.CharField("allergének", max_length=40, blank=True,
                                 help_text="EU 14 allergén számai vesszővel, pl. 1, 7 (1 glutén, 3 tojás, 7 tej, 12 szulfit)")

    class Meta:
        verbose_name = "alapanyag"
        verbose_name_plural = "alapanyagok"
        ordering = ["company", "category", "name"]
        unique_together = [("company", "name")]

    def __str__(self):
        return f"{self.name} ({self.unit})"



class SalesPlan(models.Model):
    """Tervezett heti eladás egy terméknél egy csatornán (az üzleti tervből)."""

    class Weekday(models.IntegerChoices):
        MON = 1, "hétfő"
        TUE = 2, "kedd"
        WED = 3, "szerda"
        THU = 4, "csütörtök"
        FRI = 5, "péntek"
        SAT = 6, "szombat"
        SUN = 7, "vasárnap"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="sales_plans", verbose_name="termék")
    channel = models.ForeignKey(SalesChannel, on_delete=models.CASCADE, related_name="sales_plans", verbose_name="csatorna")
    weekday = models.PositiveSmallIntegerField("nap", choices=Weekday.choices, null=True, blank=True,
                                               help_text="üres = heti összesen")
    quantity = models.PositiveIntegerField("db")

    class Meta:
        verbose_name = "értékesítési terv"
        verbose_name_plural = "értékesítési terv"
        unique_together = [("product", "channel", "weekday")]

    def __str__(self):
        day = self.get_weekday_display() if self.weekday else "hét"
        return f"{self.product} – {self.channel.name} – {day}: {self.quantity} db"


class CostItem(models.Model):
    """Havi költség tétel (üzleti terv: min / átlag / max)."""

    class Kind(models.TextChoices):
        FIXED = "fixed", "fix"
        VARIABLE = "variable", "változó"
        OTHER = "other", "egyéb"

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="cost_items", verbose_name="cég")
    name = models.CharField("megnevezés", max_length=150)
    kind = models.CharField("típus", max_length=10, choices=Kind.choices)
    monthly_min = models.DecimalField("min Ft/hó", max_digits=12, decimal_places=0, default=0)
    monthly_avg = models.DecimalField("átlag Ft/hó", max_digits=12, decimal_places=0, default=0)
    monthly_max = models.DecimalField("max Ft/hó", max_digits=12, decimal_places=0, default=0)

    class Meta:
        verbose_name = "költség tétel"
        verbose_name_plural = "költség tételek"
        ordering = ["company", "kind", "name"]
        unique_together = [("company", "name")]

    def __str__(self):
        return f"{self.name} ({self.company})"


class Room(models.Model):
    """Csarnok helyiség – ki használja, a közös költségek m² alapú felosztásához."""

    code = models.CharField("jel", max_length=10, unique=True)
    name = models.CharField("funkció", max_length=120)
    area_m2 = models.DecimalField("m²", max_digits=7, decimal_places=2)
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True,
                                verbose_name="használó cég", help_text="üres = közös")
    shared_production = models.BooleanField("közös gyártótér", default=False,
                                            help_text="mindkét cég gyárt benne (017, 018, 028, 030)")

    class Meta:
        verbose_name = "helyiség"
        verbose_name_plural = "helyiségek"
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class Equipment(models.Model):
    class Kind(models.TextChoices):
        LARGE_MACHINE = "large_machine", "nagy gép"
        SMALL_MACHINE = "small_machine", "kis gép"
        FURNITURE = "furniture", "nagy eszköz / bútor"
        TOOL = "tool", "kis eszköz"
        OTHER = "other", "egyéb"

    name = models.CharField("megnevezés", max_length=150)
    kind = models.CharField("típus", max_length=20, choices=Kind.choices, default=Kind.OTHER)
    owner = models.CharField("tulajdonos", max_length=80, blank=True)
    company = models.ForeignKey(Company, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="cég")
    dimensions = models.CharField("méret", max_length=60, blank=True)
    power_kw = models.DecimalField("teljesítmény (kW)", max_digits=6, decimal_places=2, null=True, blank=True)
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="helyiség")
    has_own_meter = models.BooleanField("saját almérő", default=False)

    class Meta:
        verbose_name = "gép / eszköz"
        verbose_name_plural = "gépek / eszközök"
        ordering = ["company", "kind", "name"]

    def __str__(self):
        return self.name


class Investment(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT, verbose_name="cég")
    group = models.CharField("csoport", max_length=120, blank=True)
    name = models.CharField("megnevezés", max_length=150)
    amount = models.DecimalField("összeg (Ft)", max_digits=12, decimal_places=0, null=True, blank=True)

    class Meta:
        verbose_name = "egyszeri beruházás"
        verbose_name_plural = "egyszeri beruházások"
        ordering = ["company", "group", "name"]

    def __str__(self):
        return self.name


def _invoice_upload_path(instance, filename):
    import os as _os
    import uuid as _uuid
    base, ext = _os.path.splitext(filename)
    return f"szamlak/{instance.month:%Y-%m}/{_uuid.uuid4().hex[:8]}_{base[:80]}{ext.lower()}"


class SharedCost(models.Model):
    """Közös költség a két cég között egy hónapra, felosztási kulccsal."""

    class Key(models.TextChoices):
        PIZZALAB = "pizzalab", "Pizza-Lab"
        SEBAJ = "sebaj", "Sebaj"
        LATER = "later", "később eldöntendő"
        AREA = "area", "mindkét cég – m² arányában"
        FIXED = "fixed", "mindkét cég – fix arány"

    class Payer(models.TextChoices):
        PIZZALAB = "pizzalab", "Pizza-Lab"
        SEBAJ = "sebaj", "Sebaj"

    month = models.DateField("hónap", help_text="a hónap első napja")
    name = models.CharField("megnevezés", max_length=150, help_text="pl. bérleti díj, villany, víz, gáz")
    amount = models.DecimalField("teljes nettó összeg (Ft)", max_digits=12, decimal_places=0)
    paid_by = models.CharField("ki fizette", max_length=10, choices=Payer.choices, blank=True)
    key = models.CharField("felosztás", max_length=10, choices=Key.choices, default=Key.LATER,
                           help_text="kit terhel a költség; a „később eldöntendő” tételek külön látszanak az elszámolásban")
    fixed_share_pizzalab = models.DecimalField("Pizza-Lab rész % (fix aránynál)", max_digits=5, decimal_places=2,
                                               null=True, blank=True)
    invoice = models.FileField("számla", upload_to=_invoice_upload_path, blank=True,
                               help_text="PDF vagy kép; csak bejelentkezve tölthető le")
    notes = models.TextField("megjegyzés", blank=True)

    class Meta:
        verbose_name = "közös költség"
        verbose_name_plural = "közös költségek"
        ordering = ["-month", "name"]

    def __str__(self):
        return f"{self.month:%Y-%m} {self.name}"

    def get_invoice_url(self):
        from django.urls import reverse
        return reverse("shared_cost_invoice", args=[self.pk]) if self.invoice else ""


class MeterReading(models.Model):
    """Almérő állás (pl. sütők külön villany/gáz mérője)."""

    company = models.ForeignKey(Company, on_delete=models.PROTECT, verbose_name="cég")
    meter = models.CharField("mérő", max_length=80)
    utility = models.CharField("közmű", max_length=20, choices=[("electricity", "villany"), ("gas", "gáz"), ("water", "víz")])
    date = models.DateField("dátum")
    reading = models.DecimalField("állás", max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = "mérőállás"
        verbose_name_plural = "mérőállások"
        ordering = ["meter", "-date"]

    def __str__(self):
        return f"{self.meter} {self.date}: {self.reading}"


class ProductionBatch(models.Model):
    """Napi gyártás – ez lesz az alapja az alapanyag-felhasználásnak és az elszámolásnak."""

    date = models.DateField("dátum")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="batches", verbose_name="termék")
    quantity = models.PositiveIntegerField("gyártott db")
    waste = models.PositiveIntegerField("selejt db", default=0)
    channel = models.ForeignKey(SalesChannel, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="kinek")
    notes = models.CharField("megjegyzés", max_length=250, blank=True)

    class Meta:
        verbose_name = "gyártás"
        verbose_name_plural = "gyártások"
        ordering = ["-date", "product"]

    def __str__(self):
        return f"{self.date} {self.product}: {self.quantity} db"


class Recipe(models.Model):
    """Receptúra lap: sütőipari % és gramm / darab, soronként kg-árral."""

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="recipes", verbose_name="cég")
    group = models.CharField("csoport", max_length=60, blank=True, help_text="pl. KENYÉR, KALÁCS, TÖLTELÉK")
    name = models.CharField("név", max_length=150)
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name="recipes",
                                verbose_name="termék", help_text="melyik eladott termék receptje")
    weight_g = models.DecimalField("tészta tömeg / db (g)", max_digits=9, decimal_places=2, null=True, blank=True)
    notes = models.TextField("megjegyzés", blank=True)

    class Meta:
        verbose_name = "receptúra"
        verbose_name_plural = "receptúrák"
        ordering = ["company", "group", "name"]
        unique_together = [("company", "group", "name")]

    def __str__(self):
        return self.name

    @property
    def cost_per_piece(self):
        return sum((line.cost for line in self.lines.all()), Decimal("0")).quantize(Decimal("0.1"))

    @property
    def allergens(self):
        """A sorok alapanyagainak allergénjei együtt, pl. "1, 7, 12"."""
        nums = set()
        for line in self.lines.select_related("ingredient"):
            if line.ingredient and line.ingredient.allergens:
                nums |= {int(x) for x in line.ingredient.allergens.replace(" ", "").split(",") if x.isdigit()}
        return ", ".join(str(n) for n in sorted(nums))


class RecipeItem(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="lines", verbose_name="receptúra")
    position = models.PositiveSmallIntegerField("sorrend", default=0)
    name = models.CharField("összetevő", max_length=150)
    ingredient = models.ForeignKey(Ingredient, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="alapanyag (árlista)")
    percent = models.DecimalField("%", max_digits=7, decimal_places=4, null=True, blank=True)
    grams = models.DecimalField("gramm / db", max_digits=9, decimal_places=3, null=True, blank=True)
    price_per_kg = models.DecimalField("ár / kg (Ft)", max_digits=10, decimal_places=2, null=True, blank=True,
                                       help_text="üresen az alapanyag árlistából számol")

    class Meta:
        verbose_name = "receptúra sor"
        verbose_name_plural = "receptúra sorok"
        ordering = ["recipe", "position"]

    def __str__(self):
        return self.name

    @property
    def unit_price(self):
        if self.price_per_kg is not None:
            return self.price_per_kg
        if self.ingredient_id:
            return self.ingredient.unit_price
        return None

    @property
    def cost(self):
        price = self.unit_price
        if price is None or self.grams is None:
            return Decimal("0")
        return self.grams * price / 1000


class Customer(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="customers", verbose_name="cég")
    name = models.CharField("név", max_length=150)
    phone = models.CharField("telefon", max_length=40, blank=True)
    channel = models.ForeignKey(SalesChannel, on_delete=models.SET_NULL, null=True, blank=True, related_name="customers",
                                verbose_name="értékesítési csatorna", help_text="pl. Baji bolt, Tatai piac, Zsigmond Terasz")
    notes = models.CharField("megjegyzés", max_length=250, blank=True)
    active = models.BooleanField("aktív", default=True)

    class Meta:
        verbose_name = "vevő"
        verbose_name_plural = "vevők"
        ordering = ["company", "name"]
        unique_together = [("company", "name")]

    def __str__(self):
        return self.name


class Order(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="orders", verbose_name="cég")
    date = models.DateField("átvétel napja")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="orders", verbose_name="vevő")
    done = models.BooleanField("átadva", default=False)
    notes = models.CharField("megjegyzés", max_length=250, blank=True)

    class Meta:
        verbose_name = "rendelés"
        verbose_name_plural = "rendelések"
        ordering = ["-date", "customer__name"]
        unique_together = [("date", "customer")]

    def __str__(self):
        return f"{self.date} {self.customer}"


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines", verbose_name="rendelés")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="termék")
    quantity = models.DecimalField("db", max_digits=7, decimal_places=2)

    class Meta:
        verbose_name = "rendelés tétel"
        verbose_name_plural = "rendelés tételek"
        unique_together = [("order", "product")]

    def __str__(self):
        return f"{self.product}: {self.quantity}"


class UserProfile(models.Model):
    """Melyik céghez tartozik a felhasználó. Üres cég = mindkét céget látja (vezető)."""

    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="profile", verbose_name="felhasználó")
    company = models.ForeignKey(Company, on_delete=models.PROTECT, null=True, blank=True, verbose_name="cég",
                                help_text="üres = mindkét cég adatait látja")

    class Meta:
        verbose_name = "felhasználó cége"
        verbose_name_plural = "felhasználók cégei"

    def __str__(self):
        return f"{self.user} – {self.company or 'mindkét cég'}"


def user_company(user):
    """A felhasználó cége, vagy None, ha mindkét céget láthatja."""
    if user.is_superuser:
        return None
    profile = getattr(user, "profile", None)
    return profile.company if profile else None


def _legal_upload_path(instance, filename):
    import datetime as _dt
    import os as _os
    import uuid as _uuid
    base, ext = _os.path.splitext(filename)
    return f"jogi/{_dt.date.today():%Y}/{_uuid.uuid4().hex[:8]}_{base[:80]}{ext.lower()}"


class LegalDocument(models.Model):
    """Jogi mappa: szerződések, engedélyek, tervdokumentációk. A fájl a szerveren,
    a webes mappán kívül van, és csak bejelentkezve tölthető le (core.views.legal_file)."""

    class Category(models.TextChoices):
        CONTRACT = "contract", "szerződés"
        PERMIT = "permit", "engedély, hatósági határozat"
        TECHNICAL = "technical", "műszaki / tervdokumentáció"
        PROPERTY = "property", "ingatlan (tulajdoni lap, bérlet)"
        CORPORATE = "corporate", "cégügyek"
        FOOD_SAFETY = "food_safety", "élelmiszerbiztonság, HACCP"
        FLOOR_PLAN = "floor_plan", "helyiségbeosztás, alaprajz"
        OTHER = "other", "egyéb"

    company = models.ForeignKey(Company, on_delete=models.PROTECT, null=True, blank=True, related_name="legal_documents",
                                verbose_name="cég", help_text="üres = közös (mindkét cég látja)")
    category = models.CharField("kategória", max_length=20, choices=Category.choices, default=Category.OTHER)
    title = models.CharField("cím", max_length=200)
    file = models.FileField("fájl", upload_to=_legal_upload_path)
    document_date = models.DateField("dokumentum kelte", null=True, blank=True)
    valid_until = models.DateField("érvényes eddig", null=True, blank=True, help_text="pl. engedély, szerződés lejárata")
    notes = models.TextField("megjegyzés", blank=True)
    uploaded_at = models.DateTimeField("feltöltve", auto_now_add=True)
    uploaded_by = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, editable=False,
                                    verbose_name="feltöltötte")

    class Meta:
        verbose_name = "jogi dokumentum"
        verbose_name_plural = "jogi dokumentumok"
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("legal_file", args=[self.pk])
