#!/usr/bin/env python3
"""Compute flight compensation under Israel's Aviation Services Law, 2012 (Tibi Law).

All amounts are the in-force figures as of 2026. They are CPI-updated every
January 1 and rounded to the nearest 10 NIS, so confirm the current-year amount
before relying on the output. This is Israel's own law, NOT EU261. Do not use
EU261 amounts for an Israel-nexus flight.

Usage:
  python compensation_calc.py --distance-km 3000 --delay-hours 9
  python compensation_calc.py --distance-km 1500 --event cancellation --notice-days 5
  python compensation_calc.py --distance-km 6000 --delay-hours 9 \
      --alternative-accepted --alternative-arrival-delay-hours 3
  python compensation_calc.py --distance-km 3000 --event cancellation \
      --notice-days 1 --flight-date 2023-10-20
  python compensation_calc.py --example
"""

import argparse
import json
import sys
from datetime import date

# 2026 in-force monetary compensation by distance band (NIS).
# alt_window_hours is the section 6(b) CANCELLATION window for the 50% reduction.
# Denied boarding has its own wider windows under section 5(c): 4 / 5 / 6 hours.
BANDS = [
    {"max_km": 2000, "amount": 1530, "alt_window_hours": 2, "denied_boarding_window_hours": 4},
    {"max_km": 4500, "amount": 2450, "alt_window_hours": 3, "denied_boarding_window_hours": 5},
    {"max_km": None, "amount": 3670, "alt_window_hours": 4, "denied_boarding_window_hours": 6},  # over 4,500 km
]

# 2026 in-force DOMESTIC monetary compensation (NIS). Domestic flights are NOT
# paid on the First Schedule bands above: section 18 of the law defers them to
# separate regulations (טיסות פנים-ארציות, 2013) with their own amounts.
DOMESTIC_ROUTES = {
    "eilat": {"amount": 300,
              "desc": "Tel Aviv (Sde Dov), Ben Gurion or Haifa to/from Eilat"},
    "ein_yahav_rosh_pina": {"amount": 180,
                            "desc": "Tel Aviv (Sde Dov) to/from Ein Yahav or Rosh Pina (Mahanayim)"},
    "other": {"amount": 240, "desc": "any other domestic route"},
}

# Section 11 exemplary damages: up to 10,000 NIS as written, indexed to 12,240
# NIS for 2026. Awarded at the court's discretion for a KNOWING breach of
# sections 5, 6, 7, 8, 9(b) or 10. Separate from, and on top of, the band amount.
EXEMPLARY_DAMAGES_MAX_2026 = 12240

INTL_DELAY_CANCELLATION_HOURS = 8
DOMESTIC_DELAY_CANCELLATION_HOURS = 3
CANCELLATION_NOTICE_DAYS = 14
LIMITATION_YEARS = 4

# Aviation Services Law (Amendment No. 2 and Temporary Provision, Iron Swords), 2025,
# section 2, published 11 February 2025. Closed windows by the date printed on the ticket.
# Section 2(a): no monetary compensation.
CLOSURE_WINDOWS_FULL = (
    (date(2023, 10, 7), date(2023, 11, 30)),
    (date(2024, 4, 12), date(2024, 4, 18)),
    (date(2024, 8, 3), date(2024, 8, 8)),
    (date(2024, 10, 1), date(2024, 10, 5)),
)
# Section 2(b): none only if the airline proves notice at least 3 days ahead.
CLOSURE_WINDOW_NOTICE = (date(2023, 12, 1), date(2024, 2, 29))
CLOSURE_NOTICE_DAYS = 3
# The waiver reaches cancellations (a long delay counts as one) and early departures,
# not denied boarding (section 5) or downgrades (section 9).
CLOSURE_EVENTS = ("cancellation", "delay", "early_departure")
AMENDMENT_PUBLISHED = date(2025, 2, 11)

EVENTS = ("cancellation", "delay", "denied_boarding", "early_departure", "downgrade")


def band_for_distance(distance_km):
    for b in BANDS:
        if b["max_km"] is None or distance_km <= b["max_km"]:
            return b
    return BANDS[-1]


def closure_status(flight_date, event, notice_days):
    """Return 'waived', 'not_waived', 'undecided' or None (no window applies)."""
    if flight_date is None or event not in CLOSURE_EVENTS:
        return None
    if any(start <= flight_date <= end for start, end in CLOSURE_WINDOWS_FULL):
        return "waived"
    if CLOSURE_WINDOW_NOTICE[0] <= flight_date <= CLOSURE_WINDOW_NOTICE[1]:
        if notice_days is None:
            return "undecided"
        return "undecided" if notice_days >= CLOSURE_NOTICE_DAYS else "not_waived"
    return None


def assess(distance_km, event, delay_hours, notice_days, domestic,
           alternative_accepted, alternative_arrival_delay_hours, exemption,
           domestic_route="other", passengers=1, ticket_type="unknown",
           alternative_offered=False, alternative_departure_early_hours=None,
           denied_boarding_reason=None, security_carveback=False,
           refused_alternative_protected_reason=False, flight_date=None):
    notes = []
    undetermined = False
    if ticket_type in ("free", "non_public"):
        notes.append(
            "Section 2(b)(2): a ticket received free of charge, or bought at a special fare "
            "not available to the public, carries NO entitlement to any benefit. The "
            "exception is a ticket issued under a frequent-flyer or benefits programme, "
            "which IS covered. No amount is computed."
        )
        return {
            "eligible_for_money": False,
            "amount_nis": 0,
            "passengers": passengers,
            "total_for_all_passengers_nis": 0,
            "exemplary_damages_max_nis_per_passenger": 0,
            "band_distance_km": None,
            "notes": notes,
            "limitation_years": LIMITATION_YEARS,
        }
    if ticket_type == "unknown":
        notes.append(
            "Ticket type not stated. Confirm it was not free and not a non-public special "
            "fare before relying on this amount (section 2(b)(2)); an award ticket bought "
            "with points IS covered.")
    if domestic:
        route = DOMESTIC_ROUTES.get(domestic_route, DOMESTIC_ROUTES["other"])
        band = {"amount": route["amount"], "alt_window_hours": None}
        base = route["amount"]
        notes.append(
            "Domestic flight: paid under the domestic regulations, NOT the "
            "international distance bands. Route category: %s = %d NIS (2026)."
            % (route["desc"], route["amount"])
        )
    else:
        band = band_for_distance(distance_km)
        base = band["amount"]

    # Decide whether a monetary trigger applies.
    eligible = False
    if event == "delay":
        threshold = DOMESTIC_DELAY_CANCELLATION_HOURS if domestic else INTL_DELAY_CANCELLATION_HOURS
        if delay_hours is not None and delay_hours >= threshold:
            eligible = True
            notes.append(
                f"Delay of {delay_hours}h meets the {threshold}h "
                f"{'domestic' if domestic else 'international'} threshold; treated as a cancellation."
            )
        else:
            notes.append(
                f"Delay under the {threshold}h threshold: assistance only, no monetary compensation."
            )
    elif event == "cancellation":
        if notice_days is not None and notice_days < CANCELLATION_NOTICE_DAYS:
            eligible = True
            notes.append(f"Cancellation with {notice_days} days notice (under 14): monetary compensation applies if no qualifying alternative was offered.")
            # Section 6(c)(2)-(3): an OFFERED alternative close enough to the original
            # removes the money, whether or not the passenger took it (section 6(d)
            # excepts a refusal on companion, security, religious or medical grounds).
            # Either timing flag implies an alternative was offered.
            offered = (alternative_offered or alternative_accepted
                       or alternative_departure_early_hours is not None
                       or alternative_arrival_delay_hours is not None)
            if offered and refused_alternative_protected_reason:
                notes.append(
                    "Section 6(d): the passenger refused the alternative because it was not offered to a "
                    "named companion, or on security, religious or medical grounds, so the section 6(c) "
                    "no-compensation carve-out does NOT apply.")
            elif offered and alternative_departure_early_hours is not None and alternative_arrival_delay_hours is not None:
                if notice_days >= 7:
                    max_early, max_late = 2, 4
                else:
                    max_early, max_late = 1, 2
                if alternative_departure_early_hours <= max_early and alternative_arrival_delay_hours <= max_late:
                    eligible = False
                    notes.append(
                        f"Section 6(c): with {notice_days} days notice, an alternative departing no more than "
                        f"{max_early}h early and landing no more than {max_late}h late removes the monetary "
                        "compensation (assistance and the refund-or-alternative choice still stand). This does "
                        "not apply if the passenger refused it on companion, security, religious or medical grounds (section 6(d)).")
            elif offered:
                undetermined = True
                notes.append(
                    "An alternative was offered but its departure AND arrival timing were not both given, so "
                    "the section 6(c) carve-out cannot be decided. No amount is stated: pass "
                    "--alternative-departure-early-hours and --alternative-arrival-delay-hours.")
        else:
            notes.append("Cancellation with 14+ days notice: generally no monetary compensation.")
    elif event == "denied_boarding":
        # Section 5(d): section 5 does not apply where boarding was refused for security,
        # the passenger's health, flight safety, or inadequate travel documents. Section 5(e)
        # restores the MONEY for a security refusal if the passenger arrived 3h+ before
        # departure, cooperated and was cleared, and held valid documents.
        if denied_boarding_reason is None:
            denied_boarding_reason = "overbooking"
            notes.append("Reason for refusal not stated: assumed overbooking. Confirm it was not security, health, flight safety or travel documents (section 5(d)).")
        if denied_boarding_reason == "overbooking":
            eligible = True
            notes.append("Involuntary denied boarding (no voluntary give-up of seat): monetary compensation applies.")
        elif denied_boarding_reason == "security" and security_carveback:
            eligible = True
            notes.append(
                "Section 5(e): refused on security grounds, but the passenger arrived at least 3 hours "
                "before departure, cooperated with the security check and was cleared, and held valid "
                "documents, so the monetary compensation is owed.")
        else:
            notes.append(
                "Section 5(d): boarding refused for %s, so section 5 does not apply and no statutory "
                "denied-boarding benefit is owed. For a SECURITY refusal, section 5(e) restores the money "
                "only if the passenger arrived 3h+ early, cooperated and was cleared, and had valid "
                "documents (pass --security-carveback)." % denied_boarding_reason)
    elif event == "early_departure":
        # Section 8(b): more than 8 hours earlier AND notice under 14 days. The statute
        # sets no separate domestic early-departure threshold, so 8h applies to both.
        early_threshold = INTL_DELAY_CANCELLATION_HOURS
        short_notice = notice_days is None or notice_days < CANCELLATION_NOTICE_DAYS
        if notice_days is None:
            notes.append("Notice not stated: section 8 applies only where notice was under 14 days; confirm it.")
        if delay_hours is not None and delay_hours > early_threshold and not short_notice:
            notes.append("Early departure notified 14 or more days ahead: section 8 gives no benefit.")
        elif delay_hours is not None and delay_hours > early_threshold:
            eligible = True
            notes.append(
                "Early departure of more than %gh with short notice: monetary compensation applies."
                % early_threshold)
        else:
            notes.append(
                "Early departure of %gh or less: refund/alternative only, no monetary "
                "compensation. Note an early departure of more than 5 and up to 8 hours "
                "still entitles the passenger to a refund or an alternative flight."
                % early_threshold)
    elif event == "downgrade":
        notes.append("Downgrade: compensation is a percentage of the ticket price per the law's Second Schedule. See references/compensation-table.md for the exact percentages by class transition.")
        notes.append(
            "Downgrade is a percentage of the ticket price the passenger PAID, so it cannot "
            "be computed from distance alone. On a package tour or charter with no separable "
            "ticket price, use the Third Schedule deemed prices in "
            "references/compensation-table.md.")
        notes.append(
            "Section 9(b) (downgrade) is one of the heads listed in section 11, so exemplary damages of "
            "up to %d NIS per passenger can be claimed on a downgrade too."
            % EXEMPLARY_DAMAGES_MAX_2026)
        return {
            "eligible_for_money": False,
            "amount_nis": None,
            "passengers": passengers,
            "total_for_all_passengers_nis": None,
            "exemplary_damages_max_nis_per_passenger": EXEMPLARY_DAMAGES_MAX_2026,
            "band_distance_km": distance_km,
            "notes": notes,
            "limitation_years": LIMITATION_YEARS,
        }

    # Iron Swords windows. Checked before any amount is stated.
    iron_claimed = bool(exemption) and "iron" in exemption.lower()
    closure = closure_status(flight_date, event, notice_days) if eligible else None
    if eligible and closure is None and iron_claimed:
        if event not in CLOSURE_EVENTS:
            notes.append(
                "The Iron Swords waiver does not cover this event: it lists cancellations and early "
                "departures (sections 6, 8 and 18), not denied boarding (section 5).")
        elif flight_date is None:
            closure = "undecided"
            notes.append(
                "The airline relies on the Iron Swords waiver but the ticketed flight date was not "
                "given. No amount is stated: pass --flight-date YYYY-MM-DD.")
        else:
            notes.append(
                "The ticketed flight date is outside every closed Iron Swords window, so that waiver "
                "does not apply. The airline would have to prove a section 6(e) ground instead.")
    elif closure == "waived":
        notes.append(
            "The ticketed flight date is inside a closed Iron Swords window (Amendment No. 2 of 2025, "
            "section 2(a)): no monetary compensation. Assistance, the refund and the choice of an "
            "alternative flight are still owed. The waiver does not affect a judgment given before "
            "the amendment took effect.")
        amount = 0
        return {
            "eligible_for_money": False,
            "amount_nis": amount,
            "passengers": passengers,
            "total_for_all_passengers_nis": amount,
            "exemplary_damages_max_nis_per_passenger": EXEMPLARY_DAMAGES_MAX_2026,
            "band_distance_km": None if domestic else distance_km,
            "notes": notes,
            "limitation_years": LIMITATION_YEARS,
        }
    elif closure == "undecided":
        notes.append(
            "The ticketed flight date is between 01.12.2023 and 29.02.2024 (Amendment No. 2 of 2025, "
            "section 2(b)): no monetary compensation IF the airline proves the passenger was notified "
            "at least 3 days before the ticketed date. No amount is stated, because that depends on "
            "the airline's proof. Assistance, the refund and the alternative flight are still owed.")
    elif closure == "not_waived":
        notes.append(
            "The ticketed flight date is between 01.12.2023 and 29.02.2024, but notice was under 3 "
            "days, so the section 2(b) waiver does not apply.")
    if eligible and flight_date is None and not iron_claimed and event in CLOSURE_EVENTS:
        notes.append(
            "Ticketed flight date not given. If it falls between 07.10.2023 and 05.10.2024, pass "
            "--flight-date before relying on this amount: closed Iron Swords windows remove it.")
    if eligible and event in CLOSURE_EVENTS and flight_date is not None and flight_date >= AMENDMENT_PUBLISHED:
        notes.append(
            "Check whether a section 9A emergency order covered this date; it could shorten the notice "
            "period or remove the compensation. This script does not know of any such order.")
    undetermined = undetermined or closure == "undecided"

    amount = base if eligible else 0
    if undetermined:
        return {
            "eligible_for_money": None,
            "amount_nis": None,
            "passengers": passengers,
            "total_for_all_passengers_nis": None,
            "exemplary_damages_max_nis_per_passenger": EXEMPLARY_DAMAGES_MAX_2026,
            "band_distance_km": distance_km,
            "notes": notes,
            "limitation_years": LIMITATION_YEARS,
        }
    if domestic and event == "cancellation" and eligible:
        notes.append(
            "Domestic cancellation: section 18 applies the law 'with the necessary changes', but the "
            "domestic money comes from the 2013 regulations; applying the section 6(c) carve-outs to a "
            "domestic flight is plausible but not verified against those regulations.")

    # 50% reduction for an accepted alternative arriving within the window.
    if eligible and alternative_accepted and band.get("alt_window_hours") is None:
        notes.append(
            "You passed --alternative-accepted on a DOMESTIC flight. The 2/3/4-hour reduction "
            "windows are set by distance band and have no domestic equivalent in the "
            "regulations, so no reduction was applied here. Confirm against the domestic "
            "regulations before telling the passenger the full amount is safe.")
    if eligible and alternative_accepted and band.get("alt_window_hours") is not None:
        # Section 5(c) gives denied boarding wider windows than section 6(b) cancellation.
        if event == "denied_boarding" and refused_alternative_protected_reason:
            window = -1  # s.5(c): no reduction in the circumstances of s.6(d)
            notes.append("Section 5(c): no 50% reduction where the passenger refused an alternative for a section 6(d) reason.")
        elif event == "denied_boarding":
            window = band["denied_boarding_window_hours"]
        else:
            window = band["alt_window_hours"]
        if alternative_arrival_delay_hours is not None and alternative_arrival_delay_hours <= window:
            amount = round(base / 2)
            notes.append(
                f"Accepted alternative arrived within {window}h of original: airline may pay half ({amount} NIS)."
            )
        else:
            notes.append(
                f"Accepted alternative arrived beyond the {window}h window: full amount stands."
            )

    if eligible and exemption and event == "denied_boarding" and not iron_claimed:
        notes.append(
            "Exemption ASSERTED by the airline (%s). Section 5 (denied boarding) lists no section 6(e) "
            "grounds in its text: no extraordinary-circumstances, strike or Shabbat ground. Its only "
            "exclusions are the section 5(d) reasons (security, health, flight safety, travel documents). "
            "Whether a court reads such a defence in is a case-law question." % exemption)
    elif eligible and exemption and not iron_claimed:
        notes.append(
            "Exemption ASSERTED by the airline (%s). This is NOT applied automatically: "
            "section 6(e) puts the burden of proof on the carrier, and there are exactly "
            "three grounds, (1) extraordinary circumstances outside its control that it "
            "could not have prevented, (2) a protected strike or lockout, (3) avoiding "
            "desecration of Shabbat or a holiday. Israeli case law reads ground (1) "
            "narrowly, so a routine technical fault is usually not an exemption. Note "
            "ground (3) does not defeat an early-departure claim under section 8(b)(1), "
            "which cross-references only grounds (1) and (2). Treat the amount below as "
            "the claim to pursue unless the carrier actually proves its ground."
            % exemption
        )
        notes.append(
            "If the exemption is ultimately proven, the monetary compensation falls away "
            "but assistance, the refund, and the alternative-flight choice are still owed."
        )

    notes.append(
        "Separately, section 11 lets the court award exemplary damages of up to %d NIS "
        "(2026 indexed) per passenger, with no proof of harm, for a KNOWING breach. "
        "Claim it explicitly in the demand letter and the statement of claim; it is often "
        "larger than the band amount itself." % EXEMPLARY_DAMAGES_MAX_2026
    )

    return {
        "eligible_for_money": eligible and amount > 0,
        "amount_nis": amount,
        "passengers": passengers,
        "total_for_all_passengers_nis": amount * passengers,
        "exemplary_damages_max_nis_per_passenger": EXEMPLARY_DAMAGES_MAX_2026,
        "band_distance_km": None if domestic else distance_km,
        "notes": notes,
        "limitation_years": LIMITATION_YEARS,
    }


def main():
    p = argparse.ArgumentParser(description="Israel Aviation Services Law compensation calculator (2026 figures)")
    p.add_argument("--distance-km", type=float)
    p.add_argument("--event", choices=EVENTS, default="delay")
    p.add_argument("--delay-hours", type=float, default=None,
                   help="Hours of delay at departure (for delay/early_departure events)")
    p.add_argument("--notice-days", type=int, default=None,
                   help="Days of advance notice (for cancellation and early departure)")
    p.add_argument("--domestic", action="store_true",
                   help="Domestic Israeli flight (3h threshold AND the separate domestic amounts)")
    p.add_argument("--domestic-route", choices=tuple(DOMESTIC_ROUTES),
                   default="other",
                   help="Which domestic route category (sets the amount): "
                        "eilat=300, ein_yahav_rosh_pina=180, other=240 NIS (2026)")
    p.add_argument("--passengers", type=int, default=1,
                   help="Number of ticketed passengers; each has a separate claim")
    p.add_argument("--alternative-accepted", action="store_true")
    p.add_argument("--alternative-offered", action="store_true",
                   help="An alternative flight was offered (for the section 6(c) carve-out), even if refused")
    p.add_argument("--alternative-departure-early-hours", type=float, default=None,
                   help="How many hours BEFORE the original departure the alternative left (0 if not earlier)")
    p.add_argument("--alternative-arrival-delay-hours", type=float, default=None)
    p.add_argument("--refused-alternative-protected-reason", action="store_true",
                   help="Passenger refused the alternative because it was not offered to a named companion, "
                        "or on security, religious or medical grounds (section 6(d))")
    p.add_argument("--denied-boarding-reason",
                   choices=("overbooking", "security", "health", "safety", "documents"),
                   default=None,
                   help="Why boarding was refused (omitted = assumed overbooking, with a note); section 5(d) excludes security, health, safety, documents")
    p.add_argument("--security-carveback", action="store_true",
                   help="Section 5(e): arrived 3h+ early, cooperated and was cleared, valid documents")
    p.add_argument("--exemption", default=None,
                   help="Exemption reason if the airline claims one (e.g. extraordinary, iron_swords). "
                        "For iron_swords also pass --flight-date")
    p.add_argument("--flight-date", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD",
                   help="Flight date printed on the ticket; applies the closed Iron Swords windows of 2023-2024")
    p.add_argument("--ticket-type",
                   choices=("paid", "award", "free", "non_public", "unknown"),
                   default="unknown",
                   help="How the ticket was obtained. free/non_public are excluded from all "
                        "benefits under s.2(b)(2); award (frequent-flyer) IS covered")
    p.add_argument("--example", action="store_true")
    args = p.parse_args()

    if args.example:
        demo = assess(3000, "delay", 9, None, False, False, None, None)
        print(json.dumps(demo, ensure_ascii=False, indent=2))
        return 0

    if args.distance_km is None and not args.domestic:
        p.error("--distance-km is required for an international flight (or use --example)")
    if args.passengers < 1:
        p.error("--passengers must be at least 1")
    if args.event in ("delay", "early_departure") and args.delay_hours is None:
        p.error("--delay-hours is required for a %s event; without it the result would "
                "wrongly read as 'no compensation owed'" % args.event)
    if args.event == "cancellation" and args.notice_days is None:
        p.error("--notice-days is required for a cancellation event")

    result = assess(
        args.distance_km, args.event, args.delay_hours, args.notice_days,
        args.domestic, args.alternative_accepted, args.alternative_arrival_delay_hours,
        args.exemption, args.domestic_route, args.passengers, args.ticket_type,
        args.alternative_offered, args.alternative_departure_early_hours,
        args.denied_boarding_reason, args.security_carveback,
        args.refused_alternative_protected_reason, args.flight_date,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
