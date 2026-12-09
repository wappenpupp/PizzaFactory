from django import forms
from django.contrib import admin
from django.db.models import Q
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User

from . import models as m
from .models import user_company

admin.site.site_header = "PizzaFactory – belső rendszer"
admin.site.site_title = "PizzaFactory"
admin.site.index_title = "Törzsadatok és elszámolás"


class CompanyScoped(admin.ModelAdmin):
    """Cégenkénti hozzáférés: a cégéhez kötött felhasználó csak a saját cége sorait látja.

    company_path: a cégre mutató mező útvonala (pl. "company" vagy "product__company").
    shared_readonly: közös adat (pl. helyiségek) – mindenki látja, de csak a vezető szerkeszti.
    """

    company_path = "company"
    shared_readonly = False
    include_shared = False  # a cég nélküli (közös) sorokat is mutatja

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        company = user_company(request.user)
        if company and not self.shared_readonly:
            cond = Q(**{self.company_path: company})
            if self.include_shared:
                cond |= Q(**{f"{self.company_path}__isnull": True})
            qs = qs.filter(cond)
        return qs

    def _scoped(self, request):
        return user_company(request.user) is not None

    def has_add_permission(self, request):
        if self.shared_readonly and self._scoped(request):
            return False
        return super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        if self.shared_readonly and self._scoped(request):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if self.shared_readonly and self._scoped(request):
            return False
        return super().has_delete_permission(request, obj)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        company = user_company(request.user)
        if company:
            model = db_field.related_model
            if model is m.Company:
                kwargs["queryset"] = m.Company.objects.filter(pk=company.pk)
            elif model in (m.Product, m.SalesChannel, m.Customer, m.Recipe):
                kwargs["queryset"] = model.objects.filter(company=company)
            elif model is m.Ingredient:
                kwargs["queryset"] = model.objects.filter(Q(company=company) | Q(company__isnull=True))
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class ScopedInline(admin.TabularInline):
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        company = user_company(request.user)
        if company and db_field.related_model in (m.Product, m.SalesChannel, m.Customer):
            kwargs["queryset"] = db_field.related_model.objects.filter(company=company)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class ProfileInline(admin.StackedInline):
    model = m.UserProfile
    can_delete = False


admin.site.unregister(User)


@admin.register(User)
class UserWithCompanyAdmin(UserAdmin):
    inlines = [ProfileInline]
    list_display = ["username", "first_name", "last_name", "company", "is_active"]

    @admin.display(description="cég")
    def company(self, obj):
        profile = getattr(obj, "profile", None)
        return profile.company if profile and profile.company else "mindkét cég"


@admin.register(m.Company)
class CompanyAdmin(CompanyScoped):
    company_path = "pk"
    list_display = ["short_name", "name", "legal_name"]


@admin.register(m.SalesChannel)
class SalesChannelAdmin(CompanyScoped):
    list_display = ["name", "company", "kind", "active"]
    list_filter = ["company", "kind", "active"]
    search_fields = ["name"]


@admin.register(m.ProductCategory)
class ProductCategoryAdmin(admin.ModelAdmin):
    search_fields = ["name"]


class ChannelPriceInline(ScopedInline):
    model = m.ChannelPrice
    extra = 0


class SalesPlanInline(ScopedInline):
    model = m.SalesPlan
    extra = 0


@admin.register(m.Product)
class ProductAdmin(CompanyScoped):
    list_display = ["name", "unit", "company", "category", "net_price", "material_cost_display", "active"]
    list_filter = ["company", "category", "active"]
    search_fields = ["name"]
    list_editable = ["net_price", "active"]
    inlines = [ChannelPriceInline, SalesPlanInline]

    @admin.display(description="anyagköltség/db")
    def material_cost_display(self, obj):
        cost = obj.material_cost
        return "–" if cost is None else f"{cost:.0f} Ft"


@admin.register(m.Ingredient)
class IngredientAdmin(CompanyScoped):
    include_shared = True
    list_display = ["name", "category", "company", "unit_price", "unit", "allergens", "supplier", "package", "out_of_stock"]
    list_editable = ["unit_price", "out_of_stock"]
    list_filter = ["company", "category", "supplier", "out_of_stock"]
    search_fields = ["name", "supplier"]


class RecipeItemInline(admin.TabularInline):
    model = m.RecipeItem
    extra = 1
    fields = ["position", "name", "ingredient", "percent", "grams", "price_per_kg", "cost_display"]
    readonly_fields = ["cost_display"]
    autocomplete_fields = ["ingredient"]

    @admin.display(description="költség / db")
    def cost_display(self, obj):
        return f"{obj.cost:.1f} Ft" if obj.pk else "–"


@admin.register(m.Recipe)
class RecipeAdmin(CompanyScoped):
    list_display = ["name", "group", "company", "product", "weight_g", "cost_display", "allergen_display"]
    list_filter = ["company", "group"]
    search_fields = ["name"]
    inlines = [RecipeItemInline]

    @admin.display(description="anyagköltség / db")
    def cost_display(self, obj):
        return f"{obj.cost_per_piece:.0f} Ft"

    @admin.display(description="allergének")
    def allergen_display(self, obj):
        return obj.allergens


@admin.register(m.Customer)
class CustomerAdmin(CompanyScoped):
    list_display = ["name", "company", "channel", "phone", "notes", "active"]
    list_editable = ["channel"]
    list_filter = ["company", "channel", "active"]
    search_fields = ["name", "phone"]


class OrderLineInline(ScopedInline):
    model = m.OrderLine
    extra = 3


@admin.register(m.Order)
class OrderAdmin(CompanyScoped):
    list_display = ["date", "customer", "company", "items", "done"]
    list_filter = ["date", "company", "done"]
    list_editable = ["done"]
    date_hierarchy = "date"
    search_fields = ["customer__name"]
    autocomplete_fields = ["customer"]
    inlines = [OrderLineInline]

    @admin.display(description="tételek")
    def items(self, obj):
        return ", ".join(f"{l.product.name} {l.quantity:g}" for l in obj.lines.select_related("product"))


@admin.register(m.SalesPlan)
class SalesPlanAdmin(CompanyScoped):
    company_path = "product__company"
    list_display = ["product", "channel", "weekday", "quantity"]
    list_filter = ["channel", "weekday", "product__company"]


@admin.register(m.CostItem)
class CostItemAdmin(CompanyScoped):
    list_display = ["name", "company", "kind", "monthly_min", "monthly_avg", "monthly_max"]
    list_filter = ["company", "kind"]
    list_editable = ["monthly_min", "monthly_avg", "monthly_max"]


@admin.register(m.Room)
class RoomAdmin(CompanyScoped):
    shared_readonly = True
    list_display = ["code", "name", "area_m2", "company", "shared_production"]
    list_filter = ["company", "shared_production"]
    list_editable = ["company", "shared_production"]


@admin.register(m.Equipment)
class EquipmentAdmin(CompanyScoped):
    shared_readonly = False
    list_display = ["name", "kind", "owner", "company", "dimensions", "power_kw", "room", "has_own_meter"]
    list_filter = ["company", "kind", "owner"]
    search_fields = ["name"]


@admin.register(m.Investment)
class InvestmentAdmin(CompanyScoped):
    list_display = ["name", "group", "company", "amount"]
    list_filter = ["company", "group"]


class SharedCostForm(forms.ModelForm):
    autofill = forms.BooleanField(
        label="Kitöltés a számlából", required=False, initial=True,
        help_text="Mentéskor a számlából magától kitölti az üres mezőket (hónap, megnevezés, nettó összeg, "
                  "megjegyzésbe a szállító és a számlaszám). Szöveges PDF-et helyben olvas; szkennelt PDF-et vagy "
                  "fotót (JPG, PNG) AI-val, ha a szerveren be van állítva az API-kulcs.")

    class Meta:
        model = m.SharedCost
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in ("month", "name", "amount"):
            self.fields[f].required = False

    def clean(self):
        data = super().clean()
        upload = self.files.get(self.add_prefix("invoice"))
        if data.get("autofill") and upload:
            from . import invoice_ai
            from .invoice_parse import parse_invoice_text, pdf_text
            info = {}
            if upload.name.lower().endswith(".pdf"):
                try:
                    info = parse_invoice_text(pdf_text(upload))
                except Exception:
                    info = {}
            source = "PDF szöveg"
            if not all(info.get(k) for k in ("date", "supplier", "net")) and invoice_ai.available() \
                    and invoice_ai.media_type(upload.name):
                try:
                    ai = invoice_ai.read_invoice(upload)
                except Exception as exc:  # hálózat / API hiba: a kézi kitöltés marad
                    ai = {}
                    self._ai_error = str(exc)[:200]
                if ai:
                    info = {k: (ai.get(k) or info.get(k)) for k in set(info) | set(ai)}
                    source = "AI (Claude)"
            if info.get("date") and not data.get("month"):
                data["month"] = info["date"].replace(day=1)
            if not data.get("name") and (info.get("supplier") or info.get("number")):
                name = info.get("supplier") or "Számla"
                if info.get("description"):
                    name = f"{name} – {info['description']}"
                data["name"] = name[:150]
            if not data.get("amount"):
                data["amount"] = info.get("net") or info.get("gross")
            extra = [f"{k}: {v}" for k, v in (("Szállító", info.get("supplier")), ("Számlaszám", info.get("number")),
                                              ("Számla kelte/teljesítés", info.get("date")),
                                              ("Bruttó", info.get("gross")), ("Forrás", source)) if v]
            if extra and "[számlából]" not in (data.get("notes") or ""):
                data["notes"] = ((data.get("notes") or "") + "\n[számlából] " + "; ".join(map(str, extra))).strip()
            # hogy a feltöltött fájl ne vesszen el: ami nem olvasható ki, azt pótoljuk és megjelöljük
            missing = []
            if not data.get("month"):
                import datetime as _dt
                data["month"] = _dt.date.today().replace(day=1)
                missing.append("hónap")
            if not data.get("name"):
                data["name"] = upload.name.rsplit(".", 1)[0][:150]
                missing.append("megnevezés")
            if not data.get("amount"):
                data["amount"] = 0
                missing.append("összeg")
            if getattr(self, "_ai_error", None):
                missing.append(f"AI-olvasás hiba: {self._ai_error}")
            if missing:
                data["notes"] = ((data.get("notes") or "") + "\n[ELLENŐRIZNI: a számlából nem olvasható: "
                                 + ", ".join(missing) + "]").strip()
        labels = {"month": "hónap", "name": "megnevezés", "amount": "összeg"}
        for f, label in labels.items():
            if data.get(f) in (None, "") and f not in self.errors:
                self.add_error(f, f"Kötelező mező ({label}); a számlából nem sikerült kiolvasni." if upload and data.get("autofill")
                               else "Ez a mező kötelező.")
        if data.get("month"):
            data["month"] = data["month"].replace(day=1)
        return data


@admin.register(m.SharedCost)
class SharedCostAdmin(CompanyScoped):
    form = SharedCostForm
    shared_readonly = True
    fields = ["invoice", "autofill", "month", "name", "amount", "paid_by", "key", "fixed_share_pizzalab", "notes"]
    list_display = ["month", "name", "amount", "paid_by", "key", "fixed_share_pizzalab", "invoice_link"]
    list_editable = ["paid_by", "key"]
    list_filter = ["month", "paid_by", "key"]

    @admin.display(description="számla")
    def invoice_link(self, obj):
        from django.utils.html import format_html
        return format_html('<a href="{}" target="_blank">megnyitás</a>', obj.get_invoice_url()) if obj.invoice else "–"


@admin.register(m.MeterReading)
class MeterReadingAdmin(CompanyScoped):
    list_display = ["meter", "utility", "company", "date", "reading"]
    list_filter = ["company", "utility", "meter"]


@admin.register(m.ProductionBatch)
class ProductionBatchAdmin(CompanyScoped):
    company_path = "product__company"
    list_display = ["date", "product", "quantity", "waste", "channel"]
    list_filter = ["date", "product__company", "channel"]
    date_hierarchy = "date"
    autocomplete_fields = ["product"]


@admin.register(m.LegalDocument)
class LegalDocumentAdmin(CompanyScoped):
    include_shared = True
    list_display = ("title", "category", "company", "document_date", "valid_until", "open_link", "uploaded_at")
    list_filter = ("category", "company")
    search_fields = ("title", "notes")
    date_hierarchy = "uploaded_at"

    @admin.display(description="megnyitás")
    def open_link(self, obj):
        from django.utils.html import format_html
        return format_html('<a href="{}" target="_blank" rel="noopener">fájl</a>', obj.get_absolute_url())

    def save_model(self, request, obj, form, change):
        if not change:
            obj.uploaded_by = request.user
        super().save_model(request, obj, form, change)
