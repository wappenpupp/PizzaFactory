from django.contrib import admin

from . import models as m

admin.site.site_header = "PizzaFactory – belső rendszer"
admin.site.site_title = "PizzaFactory"
admin.site.index_title = "Törzsadatok és elszámolás"


@admin.register(m.Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ["short_name", "name", "legal_name"]


@admin.register(m.SalesChannel)
class SalesChannelAdmin(admin.ModelAdmin):
    list_display = ["name", "company", "kind", "active"]
    list_filter = ["company", "kind", "active"]
    search_fields = ["name"]


@admin.register(m.ProductCategory)
class ProductCategoryAdmin(admin.ModelAdmin):
    search_fields = ["name"]


class ChannelPriceInline(admin.TabularInline):
    model = m.ChannelPrice
    extra = 0


class RecipeLineInline(admin.TabularInline):
    model = m.RecipeLine
    extra = 1
    autocomplete_fields = ["ingredient"]


class SalesPlanInline(admin.TabularInline):
    model = m.SalesPlan
    extra = 0


@admin.register(m.Product)
class ProductAdmin(admin.ModelAdmin):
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
class SalesPlanAdmin(admin.ModelAdmin):
    list_display = ["product", "channel", "weekday", "quantity"]
    list_filter = ["channel", "weekday", "product__company"]


@admin.register(m.CostItem)
class CostItemAdmin(admin.ModelAdmin):
    list_display = ["name", "company", "kind", "monthly_min", "monthly_avg", "monthly_max"]
    list_filter = ["company", "kind"]
    list_editable = ["monthly_min", "monthly_avg", "monthly_max"]


@admin.register(m.Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "area_m2", "company"]
    list_filter = ["company"]
    list_editable = ["company"]


@admin.register(m.Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = ["name", "kind", "owner", "company", "dimensions", "power_kw", "room", "has_own_meter"]
    list_filter = ["company", "kind", "owner"]
    search_fields = ["name"]


@admin.register(m.Investment)
class InvestmentAdmin(admin.ModelAdmin):
    list_display = ["name", "group", "company", "amount"]
    list_filter = ["company", "group"]


@admin.register(m.SharedCost)
class SharedCostAdmin(admin.ModelAdmin):
    list_display = ["month", "name", "amount", "key", "fixed_share_pizzalab"]
    list_filter = ["month", "key"]


@admin.register(m.MeterReading)
class MeterReadingAdmin(admin.ModelAdmin):
    list_display = ["meter", "utility", "company", "date", "reading"]
    list_filter = ["company", "utility", "meter"]


@admin.register(m.ProductionBatch)
class ProductionBatchAdmin(admin.ModelAdmin):
    list_display = ["date", "product", "quantity", "waste", "channel"]
    list_filter = ["date", "product__company", "channel"]
    date_hierarchy = "date"
    autocomplete_fields = ["product"]
