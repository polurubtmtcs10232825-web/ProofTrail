"""Analytically specified labels. No verifier or model calls in this module."""

# Claim names and expected verdicts describe the synthetic records, not legal facts.
EXPECTED = {
    "kyc": ("VERIFIED", "VERIFIED", {"CALL_TO_TRANSFER"}),
    "arrest": ("VERIFIED", "VERIFIED", {"CALL_TO_TRANSFER"}),
    "insider": ("VERIFIED", "INSUFFICIENT", {"CALL_TO_TRANSFER"}),
    "payments": ("VERIFIED", "VERIFIED", {"CALL_TO_TRANSFER", "FAN_IN", "FAN_OUT", "RAPID_ONWARD"}),
    "conflict": ("CONFLICTING", "VERIFIED", set()),
}


def specification(case, ids):
    target_verdict, order_verdict, patterns = EXPECTED[case["scenario"]]
    base = dict(type="TRANSFER", sender=case["sender"], receiver=case["receiver"],
                amount_minor=case["amount"], currency="INR", status="SUCCESS")

    def item(name, claim, verdict, *records):
        return dict(id=name, claim=claim, verdict=verdict, records=list(records))

    target = [("upi", 2)]
    if case["scenario"] == "kyc":
        target.append(("duplicate", 2))
    elif case["scenario"] == "conflict":
        target.append(("opposing", 2))
    answers = [
        item("target", dict(base, transaction_id="target"), target_verdict, *target),
        item("failed", dict(base, transaction_id="failed"), "REFUTED", ("upi", 3)),
        item("missing", dict(base, transaction_id="absent"), "INSUFFICIENT"),
        item("order", dict(type="TIME_ORDER", first_event_id=ids["cdr", 2],
                           second_event_id=ids["log", 2]), order_verdict, ("cdr", 2), ("log", 2)),
    ]
    if case["scenario"] == "arrest":
        answers.append(item("call_before", dict(type="CALL_BEFORE", party_a=case["sender"],
            party_b=case["receiver"], direction="EITHER", event_id=ids["cdr", 2],
            anchor_event_id=ids["upi", 2]), "VERIFIED", ("cdr", 2), ("upi", 2)))
    if case["scenario"] == "payments":
        answers.append(item("any_equal_amount", base, "AMBIGUOUS", ("upi", 2), ("upi", 5)))
    return answers, sorted(patterns)


def question(case):
    day = "January 19" if case["split"] == "heldout" else "January 12"
    text = (f"For {case['sender']} to {case['receiver']}, assess SUCCESS transfers of {case['amount']} "
            f"paise INR separately for transaction IDs target, failed, and absent. "
            f"Assess TIME_ORDER on {day} UTC: the CDR call between these parties versus their "
            "SYSLOG record at 10:00:30. Do not assess guilt or account ownership.")
    if case["scenario"] == "arrest":
        text += " Assess CALL_BEFORE for the exact CDR call and the transfer with ID target, direction EITHER."
    if case["scenario"] == "payments":
        text += " Also assess the same successful amount as an existential TRANSFER without a selector."
    return text
