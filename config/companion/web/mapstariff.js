// What charging costs, in words (#6021): plugins/maps/lib/tariff.py in the page's words, which say why each thing is so.
// maps_same_test.py runs both on the same tariffs: change them together. `now` is { clock (a Date whose UTC parts are the
// place's own clock, mapshours.js clockAt), at (s since 1970) }.
import { even } from "./mapsafir.js";

const DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"];
const SIGNS = { EUR: "€", GBP: "£" };
const money = (v, coin, unit = "", taxed = true) => `${even(v, 2).toFixed(2)} ${SIGNS[coin] || coin}${unit}${taxed ? "" : " + VAT"}`;

function paid(part, taxed) {
  if (taxed !== "NO") return [part.price, true];
  return part.vat !== undefined && part.vat !== null ? [part.price * (1 + part.vat / 100), true] : [part.price, false];
}
function onDay(rule, { clock }) {
  const day = clock.toISOString().slice(0, 10);
  return (!rule.dayOfWeek?.length || rule.dayOfWeek.includes(DAYS[(clock.getUTCDay() + 6) % 7])) && (rule.startDate || "") <= day && !(rule.endDate && day >= rule.endDate);
}
function onClock(rule, { clock }) {
  const start = rule.startTime || "00:00", at = clock.toISOString().slice(11, 16);
  let end = rule.endTime || "24:00";
  if (end === "00:00" || end === "23:59") end = "24:00";
  return start < end ? start <= at && at < end : at >= start || at < end;
}
const strong = (rule, kw) => (rule.minPower ?? 0) <= kw && !("maxPower" in rule && kw >= rule.maxPower);
function after(seconds) {
  const all = even(seconds / 60), hours = Math.floor(all / 60), minutes = all % 60;
  return [hours && `${hours} h`, minutes && `${minutes} min`].filter(Boolean).join(" ");
}

// [[rule, price, whether VAT is in it]] of the elements that price this
function parts(tariff, kind) {
  const out = [];
  for (const e of tariff.elements) {
    const rule = Object.fromEntries(Object.entries(e.restrictions || {}).filter(([, v]) => v !== null));
    if ("reservation" in rule) continue;
    for (const p of e.priceComponents) if (p.type === kind && p.price !== undefined && p.price !== null) out.push([rule, ...paid(p, tariff.taxIncluded)]);
  }
  return out;
}
function hourly(tariff, kind, now, kw) {
  const out = [];
  let begun = false;
  for (const [rule, price, taxed] of parts(tariff, kind)) {
    if (!price || !onDay(rule, now) || !onClock(rule, now) || !strong(rule, kw)) continue;
    const wait = rule.minDuration || 0;
    if (begun && !wait) continue;
    const line = money(price, tariff.currency, "/h", taxed) + (wait ? ` after ${after(wait)}` : "");
    if (!out.includes(line)) out.push(line);
    if (!wait && !("maxDuration" in rule)) break;
    begun ||= !wait;
  }
  return out;
}

// A tariff's price now for a connector of kw: { price, more, fees }, or null when it has none for it, or doesn't tell of which money
function one(tariff, now, kw) {
  const coin = tariff.currency;
  if (!coin) return null;
  const energy = parts(tariff, "ENERGY").filter(([r]) => onDay(r, now) && !r.minDuration), mine = energy.filter(([r]) => strong(r, kw));
  const current = mine.find(([r]) => onClock(r, now));
  let timed = mine.filter(([r]) => "startTime" in r), price = "", more = [];
  if (!timed.length) timed = mine.slice(0, 1);
  if (current) {
    price = money(current[1], coin, "/kWh", current[2]);
    const day = [...new Set([...timed, current].map(x => even(x[1], 2)))].sort((a, b) => a - b);
    if (day.length > 1) more.push(`${day[0].toFixed(2)}–${money(day.at(-1), coin, "", current[2])} depending on the time of day`);
    const slow = energy.find(x => "maxPower" in x[0] && !strong(x[0], kw) && onClock(x[0], now) && even(x[1], 2) !== even(current[1], 2));
    if (slow) more.push(`${money(slow[1], coin, "/kWh", slow[2])} under ${+slow[0].maxPower.toPrecision(6)} kW`);
  } else if (energy.length) return null;
  const flat = parts(tariff, "FLAT").find(([r, p]) => p && onDay(r, now) && onClock(r, now) && strong(r, kw));
  if (flat) more.unshift(money(flat[1], coin, " per session", flat[2]));
  const time = hourly(tariff, "TIME", now, kw), idle = hourly(tariff, "PARKING_TIME", now, kw);
  if (!price && time.length && !time[0].includes(" after ")) price = time.shift();
  more = [...more, ...time, ...idle.filter(line => !time.includes(line) && line !== price)
    .map(line => line.includes(" after ") ? `${line}, also after charging ends` : `${line} after charging ends`)];
  if (parts(tariff, "CONGESTION_TIME").some(([, p]) => p)) more.push("extra fee at busy times");
  if (tariff.minPrice?.afterTaxes) more.push(`minimum charge ${money(tariff.minPrice.afterTaxes, coin)}`);
  if (!price) {
    if (!more.length) return null;
    [price, ...more] = more;
  }
  return { price, more, fees: more.some(l => l.includes(" per session") || l.endsWith("/h") || l.endsWith("/h + VAT")) };
}

// Several prices of one kind of plug as one. null when none is known
export function join(costs) {
  const same = [...new Map(costs.filter(Boolean).map(c => [JSON.stringify(c), c])).values()];
  if (!same.length) return null;
  const out = same.length === 1 ? same[0]
    : { price: [...new Set(same.map(c => c.price))].join(" or "), more: same.filter(c => c.more.length).map(c => `${c.price}: ${c.more.join(", ")}`),
        fees: same.some(c => c.fees), plan: same.every(c => c.plan) ? "regular" : "" };
  return costs.every(Boolean) ? out : { ...out, more: [...out.more, "not known for all plugs"] };
}
// Of a tariff that is written wrong no price: it is an operator's slip, and not the others' end
function sound(t, now, kw) { try { return one(t, now, kw); } catch { return null; } }
const valid = (t, { at }) => (t.start || 0) <= at && at < (t.end || Infinity);
// A connector's: { price, more, fees, plan }, or null: not known. Of several, those for paying on the spot
export function price(tariffs, now, kw) {
  tariffs = tariffs.filter(t => valid(t, now));
  const spot = tariffs.filter(t => t.type === "AD_HOC_PAYMENT");
  return join((spot.length ? spot : tariffs).map(t => [t, sound(t, now, kw)]).filter(([, w]) => w).map(([t, w]) => ({ ...w, plan: t.type === "REGULAR" ? "regular" : "" })));
}
// For a row: the price, and that there is more to pay from the start
export const brief = cost => cost ? cost.price + (cost.fees ? " + fees" : "") : "";
