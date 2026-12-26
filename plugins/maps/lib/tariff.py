"""What charging costs, in words, from an operator's tariff (OCPI 2.3's elements, as chargesources.py keeps them), in the money its source
tells: the price of now with its VAT, what is added after some hours, and how it goes over the day. Only what the tariff says: without one the
price isn't known, and a rule this doesn't read is named rather than left out."""

DAYS = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")


SIGNS = {"EUR": "€", "GBP": "£"}         # any other goes by its letters: a kr is of three countries


def money(value, currency, unit="", taxed=True):
    """A price with its unit; one whose VAT isn't in it, nor told, says so wherever it goes"""
    return f"{value:.2f} {SIGNS.get(currency, currency)}{unit}{'' if taxed else ' + VAT'}"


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
    out, begun = [], False
    for rule, price, taxed in _parts(tariff, (kind,)):
        if price and _day(rule, now) and _clock(rule, now) and _power(rule, kw):
            wait = rule.get("minDuration") or 0
            if begun and not wait:
                continue
            line = f"{money(price, tariff['currency'], '/h', taxed)}{words}{' after ' + _after(wait) if wait else ''}"
            if line not in out:
                out.append(line)
            if not wait and "maxDuration" not in rule:
                break           # the first that fits holds, and this one to the end
            begun = begun or not wait
    return out


def one(tariff, now, kw):
    """A tariff's price now for a connector of kw: {price, more, fees}, or None when it has none for it, or doesn't tell of which money"""
    coin = tariff.get("currency")
    if not coin:
        return None
    # A price that starts only after a while is an addition (more), not the price
    energy = [(r, p, v) for r, p, v in _parts(tariff, ("ENERGY",)) if _day(r, now) and not r.get("minDuration")]
    mine = [x for x in energy if _power(x[0], kw)]
    current = next((x for x in mine if _clock(x[0], now)), None)
    # Those with the day's hours; the last, without any, is only for what they leave over
    timed = [x for x in mine if "startTime" in x[0]] or mine[:1]
    more = []
    if current:
        price = money(current[1], coin, "/kWh", current[2])
        day = sorted({round(x[1], 2) for x in timed} | {round(current[1], 2)})
        if len(day) > 1:
            more.append(f"{day[0]:.2f}–{money(day[-1], coin, '', current[2])} depending on the time of day")
        slow = next((x for x in energy if "maxPower" in x[0] and not _power(x[0], kw) and _clock(x[0], now) and round(x[1], 2) != round(current[1], 2)), None)
        if slow:
            more.append(f"{money(slow[1], coin, '/kWh', slow[2])} under {slow[0]['maxPower']:g} kW")
    elif energy:
        return None             # by the kWh, but not at this hour or power: no guess
    else:
        price = ""
    for _, p, taxed in [x for x in _parts(tariff, ("FLAT",)) if x[1] and _day(x[0], now) and _clock(x[0], now) and _power(x[0], kw)][:1]:
        more.insert(0, money(p, coin, " per session", taxed))
    hourly, idle = _hourly(tariff, "TIME", "", now, kw), _hourly(tariff, "PARKING_TIME", "", now, kw)
    if not price and hourly and " after " not in hourly[0]:
        price = hourly.pop(0)
    more += hourly + [f"{line} after charging ends" if " after " not in line else f"{line}, also after charging ends" for line in idle if line not in hourly and line != price]
    if any(p for _, p, _ in _parts(tariff, ("CONGESTION_TIME",))):
        more.append("extra fee at busy times")
    least = tariff.get("minPrice")
    if isinstance(least, dict) and least.get("afterTaxes"):
        more.append(f"minimum charge {money(least['afterTaxes'], coin)}")
    if not price:
        if not more:
            return None
        price, more = more[0], more[1:]
    # What is paid from the first minute beside the price: a row that has room for the price alone says there is more
    fees = any(" per session" in line or line.endswith(("/h", "/h + VAT")) for line in more)
    return {"price": price, "more": more, "fees": fees}


def valid(tariff, now):
    """Whether it holds now: a copy a day old may have one that has ended"""
    try:
        return (tariff.get("start") or 0) <= now.timestamp() < (tariff.get("end") or float("inf"))
    except TypeError:
        return False


def _one(tariff, now, kw):
    """one(), and of a tariff that is written wrong no price: it is an operator's slip, and not the others' end"""
    try:
        return one(tariff, now, kw)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def join(costs):
    """Several prices of one kind of plug as one: when they differ, each with its own additions. None when none is known"""
    same = list({repr(c): c for c in costs if c}.values())
    if not same:
        return None
    out = same[0]
    if len(same) > 1:
        out = {"price": " or ".join(dict.fromkeys(c["price"] for c in same)), "more": [f"{c['price']}: {', '.join(c['more'])}" for c in same if c["more"]],
               "fees": any(c["fees"] for c in same), "plan": "regular" if all(c.get("plan") for c in same) else ""}
    return out if all(costs) else {**out, "more": [*out["more"], "not known for all plugs"]}


def price(tariffs, now, kw):
    """A connector's: {price, more, fees, plan}, or None: not known. Of several, those for paying on the spot; plan is
    "regular" when the operator gives only its regular price."""
    tariffs = [t for t in tariffs if valid(t, now)]
    spot = [t for t in tariffs if t.get("type") == "AD_HOC_PAYMENT"]
    found = [{**w, "plan": "regular" if t.get("type") == "REGULAR" else ""} for t in spot or tariffs for w in [_one(t, now, kw)] if w]
    return join(found)


def brief(cost):
    """For a row: the price, and that there is more to pay from the start"""
    return cost["price"] + (" + fees" if cost["fees"] else "") if cost else ""
