from django.contrib import admin

from core.admin import CompanyScoped

from . import models as m


class Scoped(CompanyScoped):
    include_shared = True

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        from django.db.models import Q
        from core.models import Equipment, user_company
        company = user_company(request.user)
        if company and db_field.related_model in (m.MonitoredUnit, m.CleaningTask, Equipment):
            kwargs["queryset"] = db_field.related_model.objects.filter(Q(company=company) | Q(company__isnull=True))
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(m.MonitoredUnit)
class MonitoredUnitAdmin(Scoped):
    list_display = ["name", "room", "company", "kind", "min_c", "max_c", "checks_per_day", "active"]
    list_editable = ["min_c", "max_c", "checks_per_day", "active"]
    list_filter = ["company", "kind", "active"]


@admin.register(m.CleaningTask)
class CleaningTaskAdmin(Scoped):
    list_display = ["area", "room", "company", "frequency", "method", "chemical", "active"]
    list_editable = ["frequency", "active"]
    list_filter = ["company", "frequency", "room", "active"]
    search_fields = ["area", "method"]


@admin.register(m.CriticalLimit)
class CriticalLimitAdmin(Scoped):
    list_display = ["name", "kind", "company", "min_c", "max_c", "max_minutes", "active"]
    list_editable = ["min_c", "max_c", "max_minutes", "active"]
    list_filter = ["kind", "company", "active"]


class CustomFieldInline(admin.TabularInline):
    model = m.CustomField
    extra = 3
    fields = ["position", "label", "kind", "required", "min_value", "max_value", "ok_value", "choices", "help_text"]


@admin.register(m.CustomLog)
class CustomLogAdmin(Scoped):
    list_display = ["name", "company", "period", "times_per_period", "group", "active"]
    list_filter = ["company", "period", "active"]
    inlines = [CustomFieldInline]


@admin.register(m.CustomEntry)
class CustomEntryAdmin(Scoped):
    list_display = ["date", "log", "company", "ok", "corrective_action", "recorded_by"]
    list_filter = ["log", "company", "ok"]
    date_hierarchy = "date"
    readonly_fields = ["recorded_by", "created_at"]


class LogAdmin(Scoped):
    date_hierarchy = "date"
    list_filter = ["company"]
    readonly_fields = ["recorded_by", "created_at"]

    def get_list_display(self, request):
        return list(self.model.list_fields) + ["company", "recorded_by"]

    def save_model(self, request, obj, form, change):
        if not obj.recorded_by_id:
            obj.recorded_by = request.user
        super().save_model(request, obj, form, change)


for model in (m.TemperatureReading, m.CleaningRecord, m.ReceivingRecord, m.HeatTreatmentRecord, m.CoolingRecord,
              m.TraceRecord, m.PestCheck, m.TrainingRecord, m.HealthRecord, m.CalibrationRecord, m.MaintenanceRecord,
              m.WasteRecord, m.NonConformity, m.Verification):
    admin.site.register(model, LogAdmin)
