from django.contrib import admin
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

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        company = user_company(request.user)
        if company and not self.shared_readonly:
            qs = qs.filter(**{self.company_path: company})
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
            elif model in (m.Product, m.SalesChannel):
                kwargs["queryset"] = model.objects.filter(company=company)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class ScopedInline(admin.TabularInline):
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        company = user_company(request.user)
        if company and db_field.related_model in (m.Product, m.SalesChannel):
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


class RecipeLineInline(admin.TabularInline):
    model = m.RecipeLine
    extra = 1
    autocomplete_fields = ["ingredient"]


class SalesPlanInline(ScopedInline):
    model = m.SalesPlan
    extra = 0


@admin.register(m.Product)
class ProductAdmin(CompanyScoped):
    list_display = ["name", "unit", "company", "category", "net_price", "material_cost_display", "active"]
    list_filter = ["company", "category", "active"]
    search_fields = ["name"]
    list_editable = ["net_price", "active"]
    inlines = [ChannelPriceInline, RecipeLineInline, SalesPlanInline]

    @admin.display(description="anyagköltség/db")
    def material_cost_display(self, obj):
        cost = obj.material_cost
        return "–" if cost is None else f"{cost:.0f} Ft"


@admin.register(m.Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ["name", "unit", "unit_price", "supplier"]
    list_editable = ["unit_price"]
    search_fields = ["name", "supplier"]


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
    list_display = ["code", "name", "area_m2", "company"]
    list_filter = ["company"]
    list_editable = ["company"]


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


@admin.register(m.SharedCost)
class SharedCostAdmin(CompanyScoped):
    shared_readonly = True
    list_display = ["month", "name", "amount", "key", "fixed_share_pizzalab"]
    list_filter = ["month", "key"]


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
