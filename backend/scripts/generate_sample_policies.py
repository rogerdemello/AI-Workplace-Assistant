"""Generate realistic sample HR policy PDFs for demos and RAG testing.

    pip install fpdf2          # dev-only; not needed at runtime
    python -m scripts.generate_sample_policies

Writes PDFs to docs/sample_policies/. Upload them on the Knowledge Base page (as HR) or run
`python -m scripts.seed_policies` to load them into the local database.
The content is fictional ("Acme Corp") — replace it with your own policies for real use.
"""
from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

OUT_DIR = Path(__file__).resolve().parents[2] / "docs" / "sample_policies"

POLICIES: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "01_leave_policy.pdf": (
        "Leave Policy",
        [
            ("Purpose", "This policy explains the types of leave available to Acme Corp employees and how to request them."),
            ("Annual leave", "Every full-time employee receives 25 days of paid annual leave per calendar year. Leave accrues monthly at 2.08 days. Up to 5 unused days may be carried over to the next year and must be used by 31 March, after which they lapse."),
            ("Sick leave", "Employees may take up to 10 days of paid sick leave per year. A medical certificate is required for absences longer than 3 consecutive working days. Sick leave does not carry over."),
            ("Casual leave", "Employees receive 6 days of casual leave per year for short personal matters. Casual leave cannot be combined with annual leave for more than 5 consecutive days without HR approval."),
            ("Parental leave", "Primary caregivers receive 26 weeks of paid parental leave. Secondary caregivers receive 4 weeks. Leave may be taken within 12 months of the birth or adoption."),
            ("Bereavement leave", "Employees receive 5 paid days following the death of an immediate family member and 2 days for extended family."),
            ("How to apply", "Request leave through MARK chat or the My Day page at least 3 working days in advance for leave longer than 2 days. Your manager approves or rejects the request. Requests longer than 14 consecutive days also need HR approval."),
            ("Public holidays", "Acme Corp observes the holiday calendar published each January. Optional holidays may be taken against annual leave."),
        ],
    ),
    "02_work_from_home_policy.pdf": (
        "Work From Home and Hybrid Policy",
        [
            ("Eligibility", "Employees who have completed their 3-month probation may work from home up to 2 days per week with manager approval."),
            ("Core hours", "Everyone is expected to be available between 11:00 and 16:00 local time on working days, whether in the office or remote."),
            ("Requesting WFH", "Raise a work-from-home request through MARK chat. Requests for more than 2 days per week, or for longer remote periods of up to 4 weeks, need HR approval and a business reason."),
            ("Equipment", "The company provides a laptop and a monitor. A one-time home-office allowance of 15,000 INR is available after 6 months of service. Internet reimbursement is 1,000 INR per month for employees on hybrid schedules."),
            ("Security", "Use the company VPN on all networks. Do not work on confidential material in public places or on shared devices."),
        ],
    ),
    "03_expense_and_travel_policy.pdf": (
        "Expense and Travel Policy",
        [
            ("Submitting expenses", "Submit expense claims within 30 days of the purchase with an itemised receipt. Claims after 30 days need director approval."),
            ("Meals", "Meals while travelling are reimbursed up to 1,500 INR per day. Alcohol is not reimbursable."),
            ("Approvals", "Expenses above 10,000 INR need prior manager approval. Expenses above 50,000 INR also need finance approval."),
            ("Travel", "Book economy class for flights under 6 hours. Hotels are capped at 6,000 INR per night in metro cities and 4,000 INR elsewhere. Use the company travel desk where possible."),
            ("Reimbursement timing", "Approved expenses are paid with the next payroll cycle. Payroll is processed on the last working day of each month."),
        ],
    ),
    "04_code_of_conduct.pdf": (
        "Code of Conduct and Anti-Harassment Policy",
        [
            ("Our standards", "We treat colleagues, customers and partners with respect. Discrimination, harassment, bullying and retaliation are not tolerated in any form."),
            ("What counts as harassment", "Unwelcome conduct based on gender, race, religion, caste, age, disability, sexual orientation or any other protected characteristic, including comments, messages, gestures, images or physical contact."),
            ("How to report", "You can report a concern to HR through MARK chat, raise a ticket (anonymously if you prefer), speak to your manager or HR business partner, or contact the Internal Committee directly. You will not be penalised for reporting in good faith."),
            ("What happens next", "HR acknowledges every report within 2 working days, investigates promptly and confidentially, and keeps the reporter informed of outcomes where possible."),
            ("Conflicts of interest", "Disclose any personal relationship or financial interest that could affect your work decisions to your manager and HR."),
        ],
    ),
    "05_benefits_guide.pdf": (
        "Benefits Guide",
        [
            ("Health insurance", "All employees and their dependents (spouse, up to 2 children, and parents) are covered under the group health policy with a sum insured of 5 lakh INR. Coverage starts on the first day of employment."),
            ("Provident fund", "The company and the employee each contribute 12% of basic salary to the Provident Fund."),
            ("Learning budget", "Each employee has an annual learning budget of 30,000 INR for courses, certifications and conferences, subject to manager approval."),
            ("Wellness", "The Employee Assistance Programme offers free confidential counselling, 6 sessions per year per person, available 24x7."),
            ("Referral bonus", "Employees receive a referral bonus of 25,000 INR when a referred candidate completes 6 months with the company."),
        ],
    ),
    "06_onboarding_guide.pdf": (
        "New Joiner Onboarding Guide",
        [
            ("Before day one", "You will receive your offer documents, an IT setup form and a welcome email with your buddy's name."),
            ("Day one", "Collect your laptop from IT, complete HR documentation, and meet your manager and onboarding buddy. Your accounts for email, chat and the HR portal are created before you arrive."),
            ("First 30 days", "Complete the mandatory security and compliance training, set 30-60-90 day goals with your manager, and attend the company orientation session."),
            ("Probation", "The probation period is 3 months. Your manager holds a review at the end of month 2 and HR confirms your employment after a successful review. The notice period during probation is 15 days."),
            ("Notice period", "After confirmation, the notice period is 60 days for all employees, which may be shortened by mutual agreement."),
        ],
    ),
    "07_it_security_policy.pdf": (
        "IT and Information Security Policy",
        [
            ("Passwords", "Use passwords of at least 12 characters and a password manager. Multi-factor authentication is mandatory for email, VPN and the HR portal."),
            ("Devices", "Company laptops are encrypted and must not be shared. Report a lost or stolen device to the IT helpdesk immediately and within 2 hours."),
            ("Phishing", "Do not click links or open attachments from unknown senders. Report suspicious emails with the Report Phishing button or to security@acme.example."),
            ("Software", "Only install software from the approved catalogue. Requests for new software go through the IT helpdesk."),
            ("Data handling", "Employee and customer personal data must not be copied to personal devices or shared outside approved systems."),
        ],
    ),
    "08_holiday_calendar_2026.pdf": (
        "Holiday Calendar 2026",
        [
            ("Public holidays", "26 January Republic Day; 14 March Holi; 15 August Independence Day; 2 October Gandhi Jayanti; 8 November Diwali; 25 December Christmas Day."),
            ("Optional holidays", "Employees may choose up to 3 optional holidays per year from the published list, taken against annual leave: 31 December Year-end Shutdown, regional festivals and personal observances."),
            ("Floating shutdown", "The office is closed between 25 December and 1 January. Employees on essential support rotations receive a compensatory day off."),
        ],
    ),
}


def build_pdf(title: str, sections: list[tuple[str, str]]) -> FPDF:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 12, "Acme Corp", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(110, 110, 110)
    pdf.cell(0, 6, "Sample policy document for MARK demos - fictional content. Effective 1 January 2026.", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)
    for heading, body in sections:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, heading, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        pdf.multi_cell(0, 6, body, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
    return pdf


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for filename, (title, sections) in POLICIES.items():
        build_pdf(title, sections).output(str(OUT_DIR / filename))
        print(f"wrote {OUT_DIR / filename}")


if __name__ == "__main__":
    main()
