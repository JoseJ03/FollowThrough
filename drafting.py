"""Local example-based AI for selecting a grounded outreach outline."""

FEATURES = ("order", "quote", "date_change", "concern", "future_date")
# Fictional, labeled examples of which opener best fits each case context.
EXAMPLES = (
    ((1, 0, 0, 0, 0), "delivery"),
    ((1, 0, 1, 0, 0), "reschedule"),
    ((1, 0, 0, 1, 0), "concern"),
    ((1, 0, 1, 1, 0), "concern"),
    ((0, 1, 0, 0, 0), "quote"),
    ((0, 1, 0, 0, 1), "future"),
)
WEIGHTS = (4, 4, 2, 3, 2)


def select_outline(features):
    """Weighted one-nearest-neighbor prediction over labeled cases."""
    def distance(example):
        return sum(weight * (actual != expected)
                   for weight, actual, expected in zip(WEIGHTS, features, example[0]))
    return min(EXAMPLES, key=distance)[1]


def generate(case, channel):
    features = (
        case["kind"] == "order",
        case["kind"] == "quote",
        bool(case["date"] and case["communicated"] and case["date"] != case["communicated"]),
        bool(case["concern"]),
        bool(case["future_date"]),
    )
    outline = select_outline(features)
    opening = {
        "delivery": "I’m following up about your appliance order.",
        "reschedule": "I’m following up about a change to your appliance delivery date.",
        "concern": "I’m checking in about the concern you raised with your appliance order.",
        "quote": "I’m checking in about the appliance quote we discussed.",
        "future": "I’m following up on the timing you shared for your appliance purchase.",
    }[outline]
    if outline in {"delivery", "reschedule"} and case["date"]:
        opening += f' Our current delivery date on record is {case["date"]}.'
    if outline == "future":
        opening += f' I have {case["future_date"]} noted as your tentative purchase date.'
    closing = ("Please reply if you have any questions." if channel == "Outlook email"
               else "Is now a good time to talk about any questions?")
    return {"body": f"Hi {case['customer']},\n\n{opening} {closing}",
            "outline": outline, "features": dict(zip(FEATURES, features))}
