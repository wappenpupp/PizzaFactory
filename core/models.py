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
        """Egy egységre jutó alapanyagköltség a receptúra alapján (Ft)."""
        lines = self.recipe_lines.select_related("ingredient")
        if not lines:
            return None
        return sum((line.cost for line in lines), Decimal("0"))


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

    name = models.CharField("név", max_length=150, unique=True)
    unit = models.CharField("egység", max_length=5, choices=Unit.choices, default=Unit.KG)
    unit_price = models.DecimalField("nettó egységár (Ft)", max_digits=10, decimal_places=2, default=0)
    supplier = models.CharField("beszállító", max_length=150, blank=True)

    class Meta:
        verbose_name = "alapanyag"
        verbose_name_plural = "alapanyagok"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.unit})"


class RecipeLine(models.Model):
    """Receptúra sor: egy egység termékhez szükséges alapanyag mennyiség."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="recipe_lines", verbose_name="termék")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, verbose_name="alapanyag")
    quantity = models.DecimalField("mennyiség / termék", max_digits=10, decimal_places=4)

    class Meta:
        verbose_name = "receptúra sor"
        verbose_name_plural = "receptúra"
        unique_together = [("product", "ingredient")]

    @property
    def cost(self):
        return (self.quantity or 0) * (self.ingredient.unit_price or 0)

    def __str__(self):
        return f"{self.ingredient.name}: {self.quantity} {self.ingredient.unit}"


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


class SharedCost(models.Model):
    """Közös költség a két cég között egy hónapra, felosztási kulccsal."""

    class Key(models.TextChoices):
        AREA = "area", "használt m² arányában"
        FIXED = "fixed", "fix arány"

    month = models.DateField("hónap", help_text="a hónap első napja")
    name = models.CharField("megnevezés", max_length=150, help_text="pl. bérleti díj, villany, víz, gáz")
    amount = models.DecimalField("teljes nettó összeg (Ft)", max_digits=12, decimal_places=0)
    key = models.CharField("felosztás", max_length=10, choices=Key.choices, default=Key.AREA)
    fixed_share_pizzalab = models.DecimalField("Pizza-Lab rész % (fix aránynál)", max_digits=5, decimal_places=2,
                                               null=True, blank=True)
    notes = models.TextField("megjegyzés", blank=True)

    class Meta:
        verbose_name = "közös költség"
        verbose_name_plural = "közös költségek"
        ordering = ["-month", "name"]

    def __str__(self):
        return f"{self.month:%Y-%m} {self.name}"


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
