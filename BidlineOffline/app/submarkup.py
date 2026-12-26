"""Subcontractors' overhead and profit in a general contractor's estimate.

BidLine prices a line at material plus the crew's wages and equipment. A subcontractor adds its own overhead and profit to
that, and the general contractor's markup goes on top of what the subcontractor charges. So the estimate of a general
contractor carries two markups on subcontracted work, each on its own line:
  subcontractors  info["markup_sub"], on BidLine's price of the line and the sales tax on its material
  contractor      info["markup_ohp"], on everything, as before
It is left off what already has it or does not need it: a price typed by the user (it may be a quote), general conditions,
and trades the contractor does with its own crews (info["own_trades"]). A trade bid has its own markups (tradebid.py)."""
import hourfix
import store

DEFAULT = 21.0      # 10% overhead, then 10% profit on both, as in the trade windows. An assumption
LEGACY = 12.0       # what "Sub markup for bid leveling" was filled in with before the estimate carried it
GENERAL = ("gc", "store", "retail", "datacenter")       # builds estimated by a general contractor


def _num(v):
    try:
        return max(0.0, min(float(v), 200.0))
    except (TypeError, ValueError):
        return None


def typed(info):
    """The percent the user set, or None. An older project's leveling markup counts if it was changed from its default."""
    v = _num(info.get("markup_sub"))
    if v is None:
        v = _num(info.get("sub_markup"))
        v = None if v == LEGACY else v
    return v


def percent(info):
    """The percent the project's estimate uses."""
    if info.get("bid_trade"):
        return 0.0
    if _num(info.get("markup_sub")) is None and (hourfix.uses_old(info) or store.build_of(info.get("kind")) not in GENERAL):
        return 0.0      # the old hours come with the old price; the other builds are one contractor's own work
    v = typed(info)
    return DEFAULT if v is None else v


def level_percent(info):
    """The percent bid leveling puts on BidLine's cost to compare it with a subcontractor's bid."""
    v = typed(info)
    return v if v is not None else LEGACY if hourfix.uses_old(info) else DEFAULT


def subbed(info, trade):
    return not str(trade or "").startswith("01") and trade not in (info.get("own_trades") or [])


def sides(it, known):
    """Which sides of a line hold BidLine's price: [material, labor], 1 or 0. A typed price is taken as it is."""
    if not known or it.get("wb_rates") or it.get("price_override"):
        return [0, 0]
    return [int(it.get("mat_own") is None), int(it.get("lab_own") is None)]


def base(it, tax):
    """What the markup of a priced line goes on."""
    m, l = it.get("subbed") or (0, 0)
    return float(it["qty"]) * (m * exact(it, "mat") * (1 + tax) + l * exact(it, "lab"))


def exact(it, side):
    """A line's price per unit before it is rounded to cents, as the project's total uses it ("mat" or "lab")."""
    shown, full = float(it.get(side + "_unit") or 0), it.get(side + "_exact")
    return float(full) if full is not None and abs(float(full) - shown) < 0.0051 else shown
