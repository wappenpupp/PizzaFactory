"""A nyilvántartások listája, gyakorisága és az esedékesség számítása."""

import datetime
from dataclasses import dataclass

from django.db.models import Q

from core.models import user_company

from . import models as m


@dataclass(frozen=True)
class LogSpec:
    slug: str
    model: type
    title: str
    frequency: str  # a szabályzatban és a felületen kiírt gyakoriság
    period: str  # day / week / month / quarter / year / event
    group: str
    filter: dict | None = None  # pl. Verification típus szerint


LOGS = [
    LogSpec("homerseklet", m.TemperatureReading, "Hőmérséklet-napló", "naponta 2× (nyitáskor, záráskor)", "day",
            "Napi működés"),
    LogSpec("takaritas", m.CleaningRecord, "Takarítási-fertőtlenítési napló", "a takarítási terv szerint", "day",
            "Napi működés"),
    LogSpec("atvetel", m.ReceivingRecord, "Áruátvétel", "minden szállításkor", "event", "Napi működés"),
    LogSpec("hokezeles", m.HeatTreatmentRecord, "Hőkezelés – sütés, főzés (CCP)", "minden gyártási tételnél", "event",
            "Napi működés"),
    LogSpec("hutes", m.CoolingRecord, "Visszahűtés, fagyasztás (CCP)", "minden hűtött / fagyasztott tételnél", "event",
            "Napi működés"),
    LogSpec("tetel", m.TraceRecord, "Gyártási tétel – nyomonkövetés", "minden gyártási tételnél", "event", "Napi működés"),
    LogSpec("kartevo", m.PestCheck, "Kártevő-ellenőrzés", "havonta (saját) + a szerződés szerint", "month",
            "Időszakos"),
    LogSpec("kalibralas", m.CalibrationRecord, "Hőmérők ellenőrzése", "negyedévente", "quarter", "Időszakos"),
    LogSpec("heti-ellenorzes", m.Verification, "Heti vezetői ellenőrzés", "hetente", "week", "Időszakos",
            {"kind": "weekly"}),
    LogSpec("havi-felulvizsgalat", m.Verification, "Havi HACCP felülvizsgálat", "havonta", "month", "Időszakos",
            {"kind": "monthly"}),
    LogSpec("eves-felulvizsgalat", m.Verification, "Éves felülvizsgálat, vizsgálatok", "évente", "year", "Időszakos",
            {"kind__in": ["yearly", "water", "swab", "lab", "recall"]}),
    LogSpec("oktatas", m.TrainingRecord, "Oktatás", "belépéskor és évente", "year", "Személyzet"),
    LogSpec("egeszseg", m.HealthRecord, "Egészségügyi alkalmasság", "belépéskor, lejárat előtt", "event", "Személyzet"),
    LogSpec("karbantartas", m.MaintenanceRecord, "Karbantartás", "eseményenként", "event", "Események"),
    LogSpec("hulladek", m.WasteRecord, "Hulladék elszállítás", "elszállításonként", "event", "Események"),
    LogSpec("elteres", m.NonConformity, "Eltérés, panasz, visszahívás", "eseményenként", "event", "Események"),
]
BY_SLUG = {s.slug: s for s in LOGS}


def period_start(period, day):
    if period == "day":
        return day
    if period == "week":
        return day - datetime.timedelta(days=day.weekday())
    if period == "month":
        return day.replace(day=1)
    if period == "quarter":
        return day.replace(month=(day.month - 1) // 3 * 3 + 1, day=1)
    if period == "year":
        return day.replace(month=1, day=1)
    return None


FREQ_PERIOD = {"daily": "day", "shift": "day", "weekly": "week", "monthly": "month", "quarterly": "quarter",
               "yearly": "year"}


def visible(qs, user):
    """A cégéhez kötött felhasználó a saját cége és a közös terület sorait látja."""
    own = user_company(user)
    return qs.filter(Q(company=own) | Q(company__isnull=True)) if own else qs


def scope_filter(qs, scope):
    """scope: Company vagy None (= közös)."""
    return qs.filter(company=scope) if scope else qs.filter(company__isnull=True)


def records(spec):
    qs = spec.model.objects.all()
    return qs.filter(**spec.filter) if spec.filter else qs


def status_for(scope, day):
    """Az adott terület (cég vagy közös) esedékes feladatai: [(cím, kész, elvárt, link, megjegyzés)]."""
    rows = []
    # hőmérséklet: mérési pontonként a napi mérések száma
    units = scope_filter(m.MonitoredUnit.objects.filter(active=True), scope)
    need = sum(u.checks_per_day for u in units)
    if need:
        done = 0
        for u in units:
            done += min(u.checks_per_day, u.readings.filter(date=day).count())
        bad = scope_filter(m.TemperatureReading.objects.filter(date=day, ok=False), scope).count()
        rows.append(dict(title="Hőmérséklet mérés", freq="naponta", done=done, need=need, url="temp_sheet",
                         note=f"{bad} határon kívüli" if bad else ""))
    # takarítás gyakoriságonként
    tasks = scope_filter(m.CleaningTask.objects.filter(active=True), scope)
    for freq, label in m.Frequency.choices:
        group = [t for t in tasks if t.frequency == freq]
        if not group:
            continue
        start = period_start(FREQ_PERIOD[freq], day)
        done = sum(1 for t in group if t.records.filter(date__gte=start, date__lte=day, done=True).exists())
        rows.append(dict(title=f"Takarítás – {label}", freq=label, done=done, need=len(group), url="cleaning_sheet",
                         note=""))
    # saját (adminban felvett) nyilvántartások
    for log in scope_filter(m.CustomLog.objects.filter(active=True).exclude(period="event"), scope):
        start = period_start(log.period, day)
        n = log.entries.filter(date__gte=start, date__lte=day)
        n = (n.filter(company=scope) if scope else n.filter(company__isnull=True)).count()
        rows.append(dict(title=log.name, freq=log.get_period_display(), done=min(n, log.times_per_period),
                         need=log.times_per_period, url=f"custom:{log.pk}", note=""))
    # időszakos naplók
    for spec in LOGS:
        if spec.period in ("event", "day"):
            continue
        start = period_start(spec.period, day)
        n = scope_filter(records(spec), scope).filter(date__gte=start, date__lte=day).count()
        rows.append(dict(title=spec.title, freq=spec.frequency, done=min(n, 1), need=1, url=spec.slug, note=""))
    return rows


def expiring(user, day, days=30):
    """Lejáró egészségügyi alkalmasságok és oktatások."""
    limit = day + datetime.timedelta(days=days)
    out = []
    for model, label in ((m.HealthRecord, "egészségügyi alkalmasság"), (m.TrainingRecord, "oktatás")):
        for r in visible(model.objects.filter(valid_until__isnull=False, valid_until__lte=limit), user):
            out.append((r.valid_until, label, getattr(r, "employee", None) or r.employees.splitlines()[0], r.company))
    return sorted(out, key=lambda x: x[0])
