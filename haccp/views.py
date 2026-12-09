import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.models import Company, Product, Recipe, user_company

from . import models as m
from .allergen_rules import guess
from .forms import CustomEntryForm, form_for
from .registry import BY_SLUG, FREQ_PERIOD, LOGS, period_start, records, status_for, expiring, visible

ALLERGENS = [(1, "Glutén"), (2, "Rák"), (3, "Tojás"), (4, "Hal"), (5, "Földimogyoró"), (6, "Szója"), (7, "Tej"),
             (8, "Diófélék"), (9, "Zeller"), (10, "Mustár"), (11, "Szezám"), (12, "Szulfit"), (13, "Csillagfürt"),
             (14, "Puhatestűek")]


def _scopes(user):
    own = user_company(user)
    companies = [own] if own else list(Company.objects.all())
    return [(c.short_name, c) for c in companies] + [("Közös területek", None)]


def _day(request):
    try:
        return datetime.date.fromisoformat(request.GET.get("nap", ""))
    except ValueError:
        return timezone.localdate()


@login_required
def dashboard(request):
    day = _day(request)
    scopes = [(label, scope, status_for(scope, day)) for label, scope in _scopes(request.user)]
    groups = {}
    for spec in LOGS:
        qs = visible(records(spec), request.user)
        groups.setdefault(spec.group, []).append(
            dict(spec=spec, month_count=qs.filter(date__gte=day.replace(day=1), date__lte=day).count(),
                 last=qs.first()))
    for log in visible(m.CustomLog.objects.filter(active=True), request.user):
        qs = visible(log.entries.all(), request.user)
        groups.setdefault(log.group, []).append(
            dict(custom=log, month_count=qs.filter(date__gte=day.replace(day=1), date__lte=day).count()))
    open_nc = visible(m.NonConformity.objects.filter(closed=False), request.user).count()
    return render(request, "haccp/dashboard.html", {
        "day": day, "scopes": scopes, "groups": groups, "open_nc": open_nc,
        "expiring": expiring(request.user, day),
        "companies": [c for _, c in _scopes(request.user) if c],
    })


@login_required
def log_list(request, slug):
    spec = BY_SLUG.get(slug) or _404()
    day = _day(request)
    month = request.GET.get("honap") or f"{day:%Y-%m}"
    try:
        start = datetime.date.fromisoformat(month + "-01")
    except ValueError:
        raise Http404
    end = (start + datetime.timedelta(days=32)).replace(day=1)
    qs = visible(records(spec), request.user).filter(date__gte=start, date__lt=end).select_related("company", "recorded_by")
    fields = [spec.model._meta.get_field(n) for n in spec.model.list_fields]
    rows = []
    for obj in qs:
        cells = []
        for f in fields:
            v = getattr(obj, f.name)
            if f.choices:
                v = getattr(obj, f"get_{f.name}_display")()
            cells.append(v)
        rows.append(dict(obj=obj, cells=cells))
    prev = (start - datetime.timedelta(days=1)).replace(day=1)
    return render(request, "haccp/log_list.html", {
        "spec": spec, "rows": rows, "headers": [f.verbose_name for f in fields], "month": start,
        "prev": f"{prev:%Y-%m}", "next": f"{end:%Y-%m}",
    })


def _404():
    raise Http404


@login_required
def log_new(request, slug):
    spec = BY_SLUG.get(slug) or _404()
    fixed = dict(spec.filter) if spec.filter and "kind" in spec.filter else None
    Form = form_for(spec.model)
    initial = {}
    if spec.filter and "kind__in" in spec.filter:
        initial["kind"] = spec.filter["kind__in"][0]
    if request.method == "POST":
        form = Form(request.POST, user=request.user, fixed=fixed)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.recorded_by = request.user
            if fixed:
                for k, v in fixed.items():
                    setattr(obj, k, v)
            obj.save()
            messages.success(request, f"Rögzítve: {spec.title}")
            return redirect("haccp:log_list", slug=slug)
    else:
        form = Form(user=request.user, fixed=fixed, initial=initial)
    return render(request, "haccp/log_form.html", {"spec": spec, "form": form})


@login_required
def temp_sheet(request):
    """Napi hőmérséklet lap: minden mérési ponthoz egy beviteli mező."""
    day = _day(request)
    units = visible(m.MonitoredUnit.objects.filter(active=True), request.user).select_related("room", "company")
    errors = {}
    if request.method == "POST":
        saved = 0
        for u in units:
            raw = request.POST.get(f"u{u.pk}", "").strip().replace(",", ".")
            if not raw:
                continue
            action = request.POST.get(f"a{u.pk}", "").strip()
            try:
                value = round(float(raw), 1)
            except ValueError:
                errors[u.pk] = "nem szám"
                continue
            from decimal import Decimal
            value = Decimal(str(value))
            if not u.in_limits(value) and not action:
                errors[u.pk] = "határon kívül – írd be az intézkedést"
                continue
            m.TemperatureReading.objects.create(unit=u, company=u.company, date=day, value_c=value,
                                                corrective_action=action, recorded_by=request.user)
            saved += 1
        if saved:
            messages.success(request, f"{saved} mérés rögzítve.")
        if not errors:
            return redirect(f"{request.path}?nap={day:%Y-%m-%d}")
    rows = []
    for u in units:
        readings = list(u.readings.filter(date=day).order_by("time"))
        rows.append(dict(unit=u, readings=readings, missing=max(0, u.checks_per_day - len(readings)),
                         error=errors.get(u.pk), value=request.POST.get(f"u{u.pk}", ""),
                         action=request.POST.get(f"a{u.pk}", "")))
    return render(request, "haccp/temp_sheet.html", {"day": day, "rows": rows,
                                                     "prev": day - datetime.timedelta(days=1),
                                                     "next": day + datetime.timedelta(days=1)})


@login_required
def cleaning_sheet(request):
    """Takarítási lap: a nap / hét / hónap esedékes feladatai pipálhatóan."""
    day = _day(request)
    tasks = visible(m.CleaningTask.objects.filter(active=True), request.user).select_related("room", "company")
    if request.method == "POST":
        saved = 0
        for t in tasks:
            if request.POST.get(f"t{t.pk}"):
                m.CleaningRecord.objects.create(task=t, company=t.company, date=day, done=True,
                                                notes=request.POST.get(f"n{t.pk}", "")[:250], recorded_by=request.user)
                saved += 1
        messages.success(request, f"{saved} takarítási feladat rögzítve.")
        return redirect(f"{request.path}?nap={day:%Y-%m-%d}")
    groups = []
    for freq, label in m.Frequency.choices:
        start = period_start(FREQ_PERIOD[freq], day)
        items = []
        for t in tasks:
            if t.frequency != freq:
                continue
            rec = t.records.filter(date__gte=start, date__lte=day, done=True).select_related("recorded_by").first()
            items.append(dict(task=t, rec=rec))
        if items:
            groups.append(dict(label=label, start=start, items=items))
    return render(request, "haccp/cleaning_sheet.html", {"day": day, "groups": groups,
                                                         "prev": day - datetime.timedelta(days=1),
                                                         "next": day + datetime.timedelta(days=1)})


@login_required
def allergens(request, short_name):
    company = get_object_or_404(Company, short_name=short_name)
    own = user_company(request.user)
    if own and own != company:
        raise Http404
    rows = []
    for r in Recipe.objects.filter(company=company).select_related("product").prefetch_related("lines__ingredient"):
        nums = {int(x) for x in r.allergens.split(", ") if x}
        guessed, missing = set(), 0
        for line in r.lines.all():
            if line.ingredient_id:
                continue
            missing += 1
            g = guess(line.name, "")
            guessed |= {int(x) for x in g.split(", ") if x.isdigit()}
        flags = [2 if n in nums else 1 if n in guessed else 0 for n, _ in ALLERGENS]
        rows.append(dict(recipe=r, flags=flags, unlinked=missing))
    no_recipe = Product.objects.filter(company=company, active=True, recipes__isnull=True)
    no_allergen = company.ingredients.filter(allergens="").order_by("category", "name")
    return render(request, "haccp/allergens.html", {"company": company, "rows": rows, "allergens": ALLERGENS,
                                                    "no_recipe": no_recipe, "no_allergen": no_allergen})


def _custom_log(request, pk):
    return get_object_or_404(visible(m.CustomLog.objects.filter(active=True), request.user), pk=pk)


@login_required
def custom_list(request, pk):
    log = _custom_log(request, pk)
    day = _day(request)
    month = request.GET.get("honap") or f"{day:%Y-%m}"
    try:
        start = datetime.date.fromisoformat(month + "-01")
    except ValueError:
        raise Http404
    end = (start + datetime.timedelta(days=32)).replace(day=1)
    fields = list(log.fields.all())
    rows = []
    for e in visible(log.entries.filter(date__gte=start, date__lt=end), request.user).select_related("company", "recorded_by"):
        rows.append(dict(obj=e, cells=[e.date] + [e.values.get(str(f.pk), "–") for f in fields] + [e.ok, e.corrective_action]))
    prev = (start - datetime.timedelta(days=1)).replace(day=1)
    return render(request, "haccp/log_list.html", {
        "spec": {"title": log.name, "frequency": log.get_period_display(), "slug": None}, "custom": log,
        "rows": rows, "headers": ["dátum"] + [f.label for f in fields] + ["megfelelt", "helyesbítő intézkedés"],
        "month": start, "prev": f"{prev:%Y-%m}", "next": f"{end:%Y-%m}",
    })


@login_required
def custom_new(request, pk):
    log = _custom_log(request, pk)
    if request.method == "POST":
        form = CustomEntryForm(log, request.POST, user=request.user)
        if form.is_valid():
            form.save(request.user)
            messages.success(request, f"Rögzítve: {log.name}")
            return redirect("haccp:custom_list", pk=log.pk)
    else:
        form = CustomEntryForm(log, user=request.user)
    return render(request, "haccp/log_form.html", {"spec": {"title": log.name}, "custom": log, "form": form})
