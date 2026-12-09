from django import forms
from django.db.models import Q

from core.models import Company, Equipment, Ingredient, Product, user_company

from . import models as m


class LogForm(forms.ModelForm):
    """Egy naplóbejegyzés űrlapja; a választható cégek, termékek a felhasználó jogosultsága szerint."""

    def __init__(self, *args, user=None, fixed=None, **kwargs):
        super().__init__(*args, **kwargs)
        own = user_company(user) if user else None
        if "company" in self.fields:
            f = self.fields["company"]
            f.queryset = Company.objects.filter(pk=own.pk) if own else Company.objects.all()
            f.empty_label = "közös terület"
            if own and not self.initial.get("company"):
                self.initial["company"] = own.pk
        for name, field in self.fields.items():
            model = getattr(field, "queryset", None) is not None and field.queryset.model
            if not own or not model:
                continue
            if model in (Product,):
                field.queryset = field.queryset.filter(company=own)
            elif model in (Ingredient, Equipment, m.MonitoredUnit, m.CleaningTask):
                field.queryset = field.queryset.filter(Q(company=own) | Q(company__isnull=True))
        for name, value in (fixed or {}).items():
            if name in self.fields:
                self.fields[name].initial = value
                self.fields[name].widget = forms.HiddenInput()
        for field in self.fields.values():
            if isinstance(field.widget, forms.DateInput):
                field.widget = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
            elif isinstance(field.widget, forms.TimeInput):
                field.widget = forms.TimeInput(attrs={"type": "time"}, format="%H:%M")
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs.update(rows=3)

    def _post_clean(self):
        super()._post_clean()
        inst = self.instance
        if self.errors or "corrective_action" not in self.fields or not hasattr(inst, "compute_ok"):
            return
        try:
            ok = inst.compute_ok()
        except (TypeError, KeyError, AttributeError, ValueError):
            return
        if not ok and not self.cleaned_data.get("corrective_action"):
            self.add_error("corrective_action", "Határon kívüli érték / eltérés: írd be, mit tettél.")


def form_for(model):
    return forms.modelform_factory(model, form=LogForm, exclude=["recorded_by"])
