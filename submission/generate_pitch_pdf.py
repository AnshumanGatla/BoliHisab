from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

OUTPUT = "submission/BoliHisab_Pitch_Deck.pdf"

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="CoverTitle", parent=styles["Title"], fontSize=34, leading=40, textColor=colors.HexColor("#173929"), alignment=TA_CENTER))
styles.add(ParagraphStyle(name="CoverSub", parent=styles["Normal"], fontSize=16, leading=22, textColor=colors.HexColor("#68736c"), alignment=TA_CENTER))
styles.add(ParagraphStyle(name="Section", parent=styles["Heading2"], fontSize=20, leading=24, textColor=colors.HexColor("#174e38"), spaceBefore=10, spaceAfter=8))
styles.add(ParagraphStyle(name="BodyGreen", parent=styles["BodyText"], fontSize=11, leading=16, textColor=colors.HexColor("#17221b")))

story = [
    Spacer(1, 100), Paragraph("BoliHisab", styles["CoverTitle"]),
    Spacer(1, 12), Paragraph("Voice-first udhaar khata for Indian kirana shops", styles["CoverSub"]),
    Spacer(1, 55), Paragraph("Hackathon product demonstration", styles["CoverSub"]),
]

def section(title, paragraphs):
    story.append(Paragraph(title, styles["Section"]))
    for text in paragraphs:
        story.append(Paragraph(text, styles["BodyGreen"])); story.append(Spacer(1, 5))

section("1. Real-world problem", [
    "Neighbourhood shopkeepers often maintain customer credit in handwritten notebooks. Balances take time to calculate and records can be difficult to read or update safely.",
    "BoliHisab records credit and repayment entries in a permanent digital ledger and calculates balances from the transaction history.",
])
section("2. Working solution", [
    "The shopkeeper speaks or types a command. BoliHisab identifies the customer and amount, interprets credit or repayment, and shows the previous and updated balance.",
    "No transaction is saved until the shopkeeper confirms. Oversized repayments are rejected, and duplicate submissions are prevented.",
])
section("3. Target users", [
    "Independent kirana stores, general stores, milk shops and other small neighbourhood businesses that maintain informal customer credit.",
    "Initial pilots should be local and voluntary. This deck makes no claims of existing users, partnerships or revenue.",
])
section("4. Product features", [
    "Customer creation and duplicate prevention; customer search and profiles; credit and repayment history; filtering; database-backed dashboard; Hindi and English browser voice controls; and a manual text fallback.",
])
section("5. Technology and cost", [
    "Flask, SQLite, HTML, CSS, JavaScript and Docker Compose. Browser voice recognition is used without a paid API key.",
    "No external authentication or paid AI service is required. A small shop can run the app locally. Cloud hosting and domain costs depend on the chosen deployment.",
])
section("6. Voice fallback", [
    "Chrome and Edge may support microphone speech recognition, but support, accents and network behaviour vary.",
    "If voice is unavailable or permission is denied, the complete workflow remains usable through typed commands.",
])
section("7. Pilot and launch", [
    "1. Recruit 5–10 voluntary local shops. 2. Test realistic ledgers. 3. Observe usability and command errors. 4. Improve Hindi coverage and statement needs. 5. Add trained shopkeeper onboarding.",
])
section("8. Status and limitations", [
    "Verified locally: Flask application, SQLite persistence, customer and transaction workflows, validation, security headers and automated tests.",
    "Known limitations: browser voice accuracy is not guaranteed; no external backup service is included; the SQLite deployment is for a local or small single-instance shop.",
])

SimpleDocTemplate(OUTPUT, pagesize=A4, rightMargin=48, leftMargin=48, topMargin=42, bottomMargin=42).build(story)
print(OUTPUT)
