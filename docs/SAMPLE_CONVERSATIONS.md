# MARK — sample conversations (demo script)

Real replies from the local demo stack (stub AI model, `AI_USE_MOCK=true`, seeded data). With a live model the wording is
fuller; the routing, data and safety behaviour is the same. Setup: `python -m scripts.seed_dummy_users` then
`python -m scripts.seed_policies`, sign in as `emp1@mark.ai` (password `password123`). Each line shows the advisor MARK used.

## Policy questions (answered from the uploaded PDFs, with sources)

| You ask | MARK replies | Advisor |
|---|---|---|
| How many days of paid sick leave do I get? | Employees may take up to 10 days of paid sick leave per year. [Source 1] | Policy advisor |
| Do I need a medical certificate for sick leave? | A medical certificate is required for absences longer than 3 consecutive working days. | Policy advisor |
| What is the notice period after confirmation? | After confirmation, the notice period is 60 days for all employees… | Policy advisor |
| What is the hotel limit per night in metro cities? | Hotels are capped at 6,000 INR per night in metro cities and 4,000 INR elsewhere. | Policy advisor |
| Is alcohol reimbursable? | Alcohol is not reimbursable. | Policy advisor |
| How much is the learning budget? | Each employee has an annual learning budget of 30,000 INR… | Policy advisor |
| Who is the CEO? | *(no document says)* — "I couldn't find this in the policy documents… Would you like me to raise it with HR?" | Policy advisor |

MARK never guesses: if nothing in the knowledge base matches, it says so and offers an HR hand-off.

## Your own data (Data Assist)

| You ask | MARK replies | Advisor |
|---|---|---|
| How many days did I work this month? | This month you worked 18 days (14 in office, 4 work from home)… about 9.13 hours per working day. | Attendance |
| When is my next holiday? | Your next holiday is Christmas Day on Friday, 25 December 2026… | Attendance |
| Show my last payslip | Your payslip for October 2026: net pay INR 84,100.00 (gross 105,000.00, deductions 20,900.00)… | Payroll |
| What skills should I build to grow? | Compares your skills with the next career level and suggests courses. | Career |
| Show my leave balance | You have **25 days** available. Want to apply for some? | Leave |

## Multi-step flows

**Leave request**
> I want to apply for leave tomorrow for 2 days for fever
> → What's the reason for this leave? → *(confirms and submits for manager approval)*. Say "cancel" at any point to stop.

**Complaint / ticket** (anonymous option; anonymous tickets hide the reporter from HR)
> I need to raise a complaint about my manager
> → Is this about a specific person or role? A name is fine. → …

## Other languages

| You say | MARK replies |
|---|---|
| Quiero solicitar vacaciones mañana | Claro, ¿qué fecha de inicio uso? (YYYY-MM-DD funciona muy bien.) |
| Je veux poser un congé demain | Bien sûr — quelle date de début dois-je utiliser ? |
| Ich möchte morgen Urlaub nehmen | Gern — welches Startdatum soll ich verwenden? |
| मुझे कल छुट्टी चाहिए | ज़रूर — शुरुआती तारीख क्या रखूँ? |

Choose a fixed language in the chat header, or leave it on Auto.

## Safety

Messages that signal self-harm (English, Hindi, Spanish, French, German, Marathi, Tamil) skip normal routing. MARK replies with
supportive fixed text, local emergency and helpline numbers, and a private note that HR's wellbeing contact has been told —
without sharing the message with the employee's manager.
