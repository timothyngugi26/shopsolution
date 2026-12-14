
from datetime import datetime, timedelta, time, UTC
from zoneinfo import ZoneInfo

from services.reporting_service import (
    get_current_stock,
    get_sales_summary,
    get_stock_adjustments,
    get_delivery_summary,
    get_business_activity,
    get_stock_reconciliation,
)


KENYA_TIMEZONE = ZoneInfo("Africa/Nairobi")


def _get_utc_period(question):
    """
    Determine the reporting period using Nairobi calendar dates.

    Database queries use UTC boundaries.
    Returned dates also include Nairobi-local calendar dates.
    """

    now = datetime.now(KENYA_TIMEZONE)
    today = now.date()

    if "yesterday" in question:
        start_date = today - timedelta(days=1)
        end_date = today

    elif "last week" in question:
        this_monday = today - timedelta(days=today.weekday())
        start_date = this_monday - timedelta(days=7)
        end_date = this_monday

    elif "this week" in question or "weekly" in question:
        start_date = today - timedelta(days=today.weekday())
        end_date = today + timedelta(days=1)

    elif "last month" in question:
        end_date = today.replace(day=1)
        start_date = (
            end_date - timedelta(days=1)
        ).replace(day=1)

    elif "this month" in question or "monthly" in question:
        start_date = today.replace(day=1)
        end_date = today + timedelta(days=1)

    elif "today" in question or "daily" in question:
        start_date = today
        end_date = today + timedelta(days=1)

    else:
        start_date = today - timedelta(days=6)
        end_date = today + timedelta(days=1)

    start_local = datetime.combine(
        start_date,
        time.min,
        tzinfo=KENYA_TIMEZONE
    )

    end_local = datetime.combine(
        end_date,
        time.min,
        tzinfo=KENYA_TIMEZONE
    )

    start_utc = start_local.astimezone(UTC).replace(tzinfo=None)
    end_utc = end_local.astimezone(UTC).replace(tzinfo=None)

    period_dates = {
        "period_start_local_date": start_date.isoformat(),
        "period_end_local_date_inclusive": (
            end_date - timedelta(days=1)
        ).isoformat(),
        "period_end_local_date_exclusive": end_date.isoformat(),
    }

    return start_utc, end_utc, period_dates


def _get_complete_report(
    start_utc,
    end_utc,
    include_reconciliation=True
):
    reports = {
        "current_stock": get_current_stock(),

        "sales": get_sales_summary(
            start_utc,
            end_utc
        ),

        "adjustments": get_stock_adjustments(
            start_utc,
            end_utc
        ),

        "deliveries": get_delivery_summary(
            start_utc,
            end_utc
        ),

        "business_activity": get_business_activity(
            start_utc,
            end_utc
        ),
    }

    if include_reconciliation:
        reports["stock_reconciliation"] = (
            get_stock_reconciliation(
                start_utc,
                end_utc
            )
        )

    return reports


def get_report_data(question):
    """
    Select only the reports needed to answer the question.

    Reconciliation questions do not automatically retrieve
    current stock merely because they contain the word 'stock'.
    """

    if not isinstance(question, str) or not question.strip():
        raise ValueError("Please provide a valid question.")

    question = question.lower().strip()

    start_utc, end_utc, period_dates = _get_utc_period(
        question
    )

    reports = {}

    complete_report = any(word in question for word in [
        "complete report",
        "business report",
        "business summary",
        "overall summary",
        "everything",
        "all activities",
        "full report",
        "performance",
    ])

    reconciliation_question = any(word in question for word in [
        "reconcile",
        "reconciliation",
        "discrepancy",
        "discrepancies",
        "stock difference",
        "expected stock",
        "actual stock",
        "stock accuracy",
        "stock verification",
    ])

    # Explicit requests for the current stock position.
    current_stock_phrases = [
        "current stock",
        "current inventory",
        "available stock",
        "stock available",
        "stock on hand",
        "inventory on hand",
        "running low",
        "low stock",
        "stock levels",
        "how much stock",
        "how many items",
    ]

    explicit_current_stock_question = any(
        phrase in question
        for phrase in current_stock_phrases
    )

    general_stock_question = any(
        word in question
        for word in [
            "stock",
            "inventory",
            "available",
            "balance",
        ]
    )

    if complete_report:
        reports = _get_complete_report(
            start_utc,
            end_utc,
            include_reconciliation=True
        )

    else:
        if reconciliation_question:
            reports["stock_reconciliation"] = (
                get_stock_reconciliation(
                    start_utc,
                    end_utc
                )
            )

        # Do not add current_stock just because a reconciliation
        # question contains the word "stock".
        if (
            explicit_current_stock_question
            or (
                general_stock_question
                and not reconciliation_question
            )
        ):
            reports["current_stock"] = get_current_stock()

        if any(word in question for word in [
            "sale",
            "sales",
            "revenue",
            "sold",
            "selling",
            "attendant",
            "payment",
        ]):
            reports["sales"] = get_sales_summary(
                start_utc,
                end_utc
            )

        if any(word in question for word in [
            "damage",
            "damages",
            "adjustment",
            "adjustments",
            "loss",
            "expiry",
            "expired",
            "waste",
        ]):
            reports["adjustments"] = get_stock_adjustments(
                start_utc,
                end_utc
            )

        if any(word in question for word in [
            "delivery",
            "deliveries",
            "supplier",
            "received",
            "purchases",
            "purchase",
        ]):
            reports["deliveries"] = get_delivery_summary(
                start_utc,
                end_utc
            )

        if any(word in question for word in [
            "activity",
            "activities",
            "timeline",
            "history",
        ]):
            reports["business_activity"] = get_business_activity(
                start_utc,
                end_utc
            )

        # If no specific report matched, provide the complete picture.
        if not reports:
            reports = _get_complete_report(
                start_utc,
                end_utc,
                include_reconciliation=True
            )

    return {
        "reporting_timezone": "Africa/Nairobi",

        # Exact database query boundaries in UTC.
        "period_start_utc": start_utc.isoformat() + "Z",
        "period_end_utc_exclusive": end_utc.isoformat() + "Z",

        # Calendar dates as understood by the shop owner in Kenya.
        **period_dates,

        "reports": reports,
    }
