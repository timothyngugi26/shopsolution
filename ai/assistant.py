
import json

from ai.gateway import generate_ai_response
from ai.prompts import SYSTEM_PROMPT
from ai.tools import get_report_data


def ask_shopstock_ai(question):
    """
    Answer a business question using approved ShopStock reports.

    Python retrieves and calculates the reports.
    The AI explains the results in simple language.

    This assistant is read-only.
    """

    if not isinstance(question, str) or not question.strip():
        raise ValueError(
            "Please enter a question for ShopStock AI."
        )

    question = question.strip()

    # Step 1: Retrieve approved reports from Python.
    report_data = get_report_data(question)

    # Step 2: Prepare the official reporting period.
    timezone = report_data["reporting_timezone"]

    start_date = report_data["period_start_local_date"]
    end_date = report_data["period_end_local_date_inclusive"]

    reporting_period = (
        f"{start_date} to {end_date}"
    )

    # Step 3: Convert the actual Python report data into JSON.
    # These figures and timestamps are the source of truth.
    report_json = json.dumps(
        report_data,
        indent=2,
        ensure_ascii=False
    )

    # Step 4: Give the AI strict reporting instructions.
    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        },
        {
            "role": "user",
            "content": (
                f"SHOP OWNER'S QUESTION:\n"
                f"{question}\n\n"

                f"OFFICIAL REPORTING PERIOD:\n"
                f"{reporting_period}\n\n"

                f"REPORTING TIMEZONE:\n"
                f"{timezone}\n\n"

                "MANDATORY INSTRUCTIONS FOR THIS REPORT:\n\n"

                "1. Use only the supplied Python report data.\n"

                "2. Python-calculated quantities, totals and "
                "balances are final. Never recalculate them.\n"

                "3. When a base quantity is supplied, use it "
                "exactly as provided. Do not multiply it again.\n"

                "4. For example, if 2 cartons have a supplied "
                "base quantity of 40 pieces, report 40 pieces, "
                "not 80 pieces.\n"

                "5. Preserve the order of business activity "
                "records exactly as supplied by Python.\n"

                "6. Use timestamp_nairobi for Nairobi dates "
                "and times when it is available.\n"

                "7. Group products belonging to the same sale "
                "transaction together where the data identifies "
                "them as one sale.\n"

                "8. Do not duplicate transactions or count "
                "individual sale items as separate sales.\n"

                "9. Clearly distinguish current stock from "
                "historical closing stock.\n"

                "10. Do not reinterpret reporting dates "
                "from UTC timestamps.\n"

                "11. Do not invent report generation timestamps.\n"

                "12. Never combine incompatible base units.\n"

                "13. Explain reconciliation using the figures "
                "already calculated by Python.\n"

                "14. Do not claim that reconciliation proves "
                "a physical stock count.\n"

                "15. Do not invent profit or cost-of-goods figures.\n"

                "16. Complete the answer. Keep it concise, "
                "accurate and easy for a shop owner to understand.\n\n"

                f"SHOPSTOCK REPORT DATA:\n"
                f"{report_json}\n\n"

                "Prepare the requested report using the supplied "
                "business records. Accuracy is more important "
                "than adding unnecessary explanations."
            )
        }
    ]

    # Step 5: Generate the AI explanation.
    ai_result = generate_ai_response(
        messages=messages,
        temperature=0.1,
        max_tokens=5000
    )

    return {
        "success": True,
        "question": question,
        "answer": ai_result["answer"],
        "model": ai_result["model"],
        "usage": ai_result["usage"],
        "reports_used": list(report_data["reports"].keys()),
        "reporting_timezone": timezone,
        "reporting_period": reporting_period,
    }
