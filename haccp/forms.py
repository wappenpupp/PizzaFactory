from django import forms
from django.db.models import Q

from core.models import Company, Equipment, Ingredient, Product, user_company

from . import models as m


def product_queryset():
    return Product.objects.filter(active=True).select_related("company").order_by("company__short_name", "name")


def product_label(p):
    return f"{p.company} · {p}"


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
            if model is Product:
                # minden termék választható, mindkét cégtől (a közös gyártótér miatt)
                field.queryset = product_queryset()
                field.label_from_instance = product_label
            elif model is Ingredient:
                field.queryset = Ingredient.objects.select_related("company").order_by("company__short_name", "name")
                field.label_from_instance = lambda i: f"{i.company or 'közös'} · {i.name}"
            elif own and model in (Equipment, m.MonitoredUnit, m.CleaningTask):
                field.queryset = field.queryset.filter(Q(company=own) | Q(company__isnull=True))
            elif model is m.CriticalLimit:
                field.label_from_instance = lambda lim: f"{lim.name} – {lim.describe()}"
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


class CustomEntryForm(forms.Form):
    """Saját nyilvántartás űrlapja a típushoz felvett mezőkből."""

    def __init__(self, log, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from core.models import Room
        self.log = log
        own = user_company(user) if user else None
        self.fields["date"] = forms.DateField(label="Dátum", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                                              initial=m.today)
        if log.company_id:
            companies = Company.objects.filter(pk=log.company_id)
        else:
            companies = Company.objects.filter(pk=own.pk) if own else Company.objects.all()
        self.fields["company"] = forms.ModelChoiceField(companies, required=bool(log.company_id), label="Cég / terület",
                                                        empty_label="közös terület",
                                                        initial=log.company_id or (own.pk if own else None))
        self.custom = list(log.fields.all())
        for f in self.custom:
            kw = dict(label=f.label, required=f.required and f.kind != "bool",
                      help_text=" · ".join(x for x in (f.help_text, f"határ: {f.limits}" if f.limits else "") if x))
            if f.kind == "text":
                field = forms.CharField(max_length=250, **kw)
            elif f.kind == "longtext":
                field = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), **kw)
            elif f.kind in ("number", "temp"):
                field = forms.DecimalField(max_digits=9, decimal_places=2, **kw)
            elif f.kind == "bool":
                field = forms.BooleanField(**kw)
            elif f.kind == "date":
                field = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), **kw)
            elif f.kind == "time":
                field = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}), **kw)
            elif f.kind == "choice":
                opts = [(c.strip(), c.strip()) for c in f.choices.splitlines() if c.strip()]
                field = forms.ChoiceField(choices=[("", "---------")] + opts, **kw)
            elif f.kind == "product":
                field = forms.ModelChoiceField(product_queryset(), **kw)
                field.label_from_instance = product_label
            elif f.kind == "ingredient":
                field = forms.ModelChoiceField(Ingredient.objects.select_related("company").order_by("company__short_name", "name"), **kw)
                field.label_from_instance = lambda i: f"{i.company or 'közös'} · {i.name}"
            elif f.kind == "equipment":
                field = forms.ModelChoiceField(Equipment.objects.all(), **kw)
            else:
                field = forms.ModelChoiceField(Room.objects.all(), **kw)
            self.fields[f.key] = field
        self.fields["corrective_action"] = forms.CharField(label="Helyesbítő intézkedés", max_length=250, required=False,
                                                           help_text="kötelező, ha valamelyik érték a határon kívül van")

    def clean(self):
        data = super().clean()
        self.bad = [f.label for f in self.custom if f.key in data and not f.passes(data.get(f.key))]
        if self.bad and not data.get("corrective_action"):
            self.add_error("corrective_action", "Határon kívüli érték (" + ", ".join(self.bad) + "): írd be, mit tettél.")
        return data

    def save(self, user):
        data = self.cleaned_data
        values = {}
        for f in self.custom:
            v = data.get(f.key)
            if v in (None, ""):
                continue
            if f.kind == "bool":
                v = "igen" if v else "nem"
            elif f.kind == "product":
                v = product_label(v)
            elif hasattr(v, "isoformat"):
                v = v.strftime("%H:%M") if f.kind == "time" else v.isoformat()
            values[str(f.pk)] = str(v)
        return m.CustomEntry.objects.create(log=self.log, company=data.get("company"), date=data["date"], values=values,
                                            ok=not self.bad, corrective_action=data.get("corrective_action", ""),
                                            recorded_by=user)
