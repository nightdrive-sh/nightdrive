"""What charging costs, in words, from an operator's tariff (OCPI 2.3's elements, as fintraffic.py keeps them): the price of
now with its VAT, what is added after some hours, and how it goes over the day. Only what the tariff says: without one the
price isn't known, and a rule this doesn't read is named rather than left out."""

DAYS = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")
UNTAXED = "VAT not included"


def money(value):
    return f"{value:.2f} €"


def _price(part, taxed):
    """(the price a payer sees, whether VAT is in it): most tariffs are without it and tell its share, Tesla's doesn't"""
    if taxed == "NO":
        return (part["price"] * (1 + part["vat"] / 100), True) if part.get("vat") is not None else (part["price"], False)
    return part["price"], True


def _day(rule, now):
    day = now.date().isoformat()
    return (not rule.get("dayOfWeek") or DAYS[now.weekday()] in rule["dayOfWeek"]) and rule.get("startDate", "") <= day \
        and not (rule.get("endDate") and day >= rule["endDate"])


def _clock(rule, now):
    start, end, at = rule.get("startTime") or "00:00", rule.get("endTime") or "24:00", now.strftime("%H:%M")
    end = "24:00" if end in ("00:00", "23:59") else end
    return start <= at < end if start < end else at >= start or at < end


def _power(rule, kw):
    return rule.get("minPower", 0) <= kw and not ("maxPower" in rule and kw >= rule["maxPower"])


def _after(seconds):
    hours, minutes = divmod(round(seconds / 60), 60)
    return " ".join([f"{hours} h"] * bool(hours) + [f"{minutes} min"] * bool(minutes))


def _parts(tariff, kinds):
    """(rule, price, whether VAT is in it) of the elements that price any of these, in their order; what is only for a
    reservation is no charging's"""
    for e in tariff["elements"]:
        rule = {k: v for k, v in (e.get("restrictions") or {}).items() if v is not None}
        if "reservation" in rule:
            continue
        for p in e["priceComponents"]:
            if p["type"] in kinds and p.get("price") is not None:
                yield (rule, *_price(p, tariff.get("taxIncluded")))


def _hourly(tariff, kind, words, now, kw):
    """The lines of a price by the hour: from the start, or after how long"""
    out = []
    for rule, price, _ in _parts(tariff, (kind,)):
        if price and _day(rule, now) and _clock(rule, now) and _power(rule, kw):
            wait = rule.get("minDuration") or 0
            line = f"{money(price)}/h{words}{' after ' + _after(wait) if wait else ''}"
            if line not in out:
                out.append(line)
            if not wait:
                break           # the first that fits holds
    return out


def one(tariff, now, kw):
    """A tariff's price now for a connector of kw: {price, more}, or None when it has none for it"""
    # A price that starts only after a while is an addition (more), not the price
    energy = [(r, p, v) for r, p, v in _parts(tariff, ("ENERGY",)) if _day(r, now) and not r.get("minDuration")]
    mine = [x for x in energy if _power(x[0], kw)]
    current = next((x for x in mine if _clock(x[0], now)), None)
    # Those with the day's hours; the last, without any, is only for what they leave over
    timed = [x for x in mine if "startTime" in x[0]] or mine[:1]
    more = []
    if current:
        price = f"{money(current[1])}/kWh"
        day = sorted({round(x[1], 2) for x in timed} | {round(current[1], 2)})
        if len(day) > 1:
            more.append(f"{day[0]:.2f}–{day[-1]:.2f} € over the day")
        slow = next((x for x in energy if "maxPower" in x[0] and not _power(x[0], kw) and _clock(x[0], now) and round(x[1], 2) != round(current[1], 2)), None)
        if slow:
            more.append(f"{money(slow[1])}/kWh under {slow[0]['maxPower']:g} kW")
    elif energy:
        return None             # by the kWh, but not at this hour or power: no guess
    else:
        price = ""
    for _, p, _ in [x for x in _parts(tariff, ("FLAT",)) if x[1] and _day(x[0], now) and _clock(x[0], now) and _power(x[0], kw)][:1]:
        more.insert(0, f"{money(p)} a start")
    hourly, idle = _hourly(tariff, "TIME", "", now, kw), _hourly(tariff, "PARKING_TIME", "", now, kw)
    if not price and hourly and " after " not in hourly[0]:
        price = hourly.pop(0)
    more += hourly + [f"{line} once full" if " after " not in line else f"{line}, also once full" for line in idle if line not in hourly and line != price]
    if any(p for _, p, _ in _parts(tariff, ("CONGESTION_TIME",))):
        more.append("a fee when the site is busy")
    least = tariff.get("minPrice") or {}
    if least.get("afterTaxes"):
        more.append(f"at least {money(least['afterTaxes'])}")
    if not price:
        if not more:
            return None
        price, more = more[0], more[1:]
    if not all(v for _, _, v in _parts(tariff, ("ENERGY", "TIME", "FLAT", "PARKING_TIME"))):
        more.insert(0, UNTAXED)
    return {"price": price, "more": more}


def valid(tariff, now):
    """Whether it holds now: a copy a day old may have one that has ended"""
    return (tariff.get("start") or 0) <= now.timestamp() < (tariff.get("end") or float("inf"))


def price(tariffs, now, kw):
    """A connector's: {price, more, plan}, or None: not known. Of several, the ones paid without a contract; plan is "regular"
    when it has only the operator's own customers' price. Different prices for the same plug are given both."""
    tariffs = [t for t in tariffs if valid(t, now)]
    open_ = [t for t in tariffs if t.get("type") == "AD_HOC_PAYMENT"]
    found = [w for w in (one(t, now, kw) for t in open_ or tariffs) if w]
    if not found:
        return None
    prices = list(dict.fromkeys(w["price"] for w in found))
    more = found[0]["more"] if len(prices) == 1 else []
    return {"price": " or ".join(prices[:3]), "more": more, "plan": "regular" if not open_ and all(t.get("type") == "REGULAR" for t in tariffs) else ""}
