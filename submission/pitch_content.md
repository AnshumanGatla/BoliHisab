# BoliHisab Pitch

## Problem
Neighbourhood retailers spend time maintaining handwritten udhaar records and repeatedly calculating customer balances. A mistaken entry or unreadable notebook can cause disputes.

## Solution
BoliHisab is a local, voice-first digital khata. It records credit and repayment transactions in SQLite, calculates balances from transaction history, and requires confirmation before a transaction is saved.

## Target users
Independent kirana shops, general stores, milk shops, and small neighbourhood businesses that maintain informal customer credit.

## Proposed market opportunity
The initial opportunity is India’s long tail of independent shops. Market size must be measured through local pilot outreach; this project makes no unsupported revenue or adoption claims.

## Key features
- Customer creation and search
- Credit and repayment entries
- Voice recognition in supported browsers
- Manual text command fallback
- Confirmation with previous and updated balance
- Customer profiles and complete history
- Dashboard summaries from real database records
- SQLite persistence and Docker deployment

## Technology
Flask, HTML, CSS, JavaScript, SQLite, Browser Web Speech API, Docker Compose.

## Dependencies and costs
The base application has no paid API or authentication dependency. No voice API key is needed. Browser voice support depends on the browser and recognition provider. Hosting cost depends on deployment choices.

## Fallback mechanism
If microphone or voice recognition is unavailable, all transaction workflows remain usable through text commands and normal forms.

## Pilot and launch plan
1. Recruit 5–10 voluntary shopkeepers for a local pilot.
2. Test with realistic customer names and small ledgers.
3. Collect usability and error observations.
4. Improve Hindi command coverage and print/export needs.
5. Add local-language shopkeeper training material.

## Limitations
Voice recognition accuracy varies. English and Hindi speech recognition coverage is browser-dependent and is not guaranteed. Repayments above the outstanding balance are rejected. The supplied SQLite deployment is intended for a small local or single-instance shop.

## Future improvements
Daily summaries, customer statements, correction entries, due-date reminders, CSV export, and data backup tools.
