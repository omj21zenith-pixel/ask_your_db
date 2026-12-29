# Ask Your Database: Product Overview

*For business stakeholders. For the technical build plan, see `PROJECT_SPEC.md`.*

---

## 1. Summary

Ask Your Database lets staff ask questions about company data in plain English, such as *"What were total sales last month?"* or *"Which products sold best in the North region?"*, and get an answer within seconds. They do not need to know SQL or wait for an analyst.

Each answer has three parts:
- a short written summary,
- a table of results, with a simple chart where useful,
- the exact database query used, so analysts can check it.

Each person sees only the data they are allowed to see. The database enforces this, not the AI, so the AI cannot be tricked into showing someone another region's figures.

Administrators get a separate dashboard. There they manage users and access, review all activity, watch how the AI assistant is behaving, and look into problems.

---

## 2. The problem it solves

| Today | With Ask Your Database |
|---|---|
| Simple data questions go into an analyst's queue and can take days | Answers in seconds, any time |
| Only people who know SQL or BI tools can explore data | Anyone who can type a question can explore |
| Spreadsheet exports spread data with little control | Access follows each user's permissions, and every question and download is logged |
| It is hard to know who looked at what | A complete activity log of every question, answer and download |

---

## 3. Who uses it

| User | What they do |
|---|---|
| **Business users** (sales, operations, managers) | Ask questions, review answers, download results, return to past conversations |
| **Administrators** | Everything business users can do, plus manage people and access, edit data through forms, review all activity, and monitor the AI assistant |

Access is managed through **groups**. Each group is allowed to see certain **regions**, and a user sees data for every region their groups cover. Example: someone in the "North" group sees only North figures. Someone in "All Regions" sees everything.

---

## 4. How it works, in plain terms

1. A user signs in with email and password.
2. They type a question in a chat window.
3. The AI assistant reads the structure of the database (table and column names, not the data). It also reads the company's business definitions, such as what counts as "revenue".
4. It writes a database query, and a safety check inspects the query before it runs.
5. The query runs **with that user's permissions only**. If it fails, the assistant corrects it and tries again, within a set limit.
6. The user gets a summary, a table and the query used.
7. If the question is unclear, the assistant asks a clarifying question instead of guessing.
8. Everything is recorded for administrators to review.

**Sample setting for the first version:** an online shop with products, customers, orders and four sales regions. All data is made up (synthetic).

**Demonstration:** two users, one in the North group and one in the South group, ask the same question, *"What were total sales?"*. Each gets a different total, and each total is correct for that user's regions. An administrator then sees both questions in the activity log.

---

## 5. Features

### 5.1 For business users

| Feature | What it means |
|---|---|
| **Secure sign-in** | Email and password. Forgotten passwords are reset with a code sent by email |
| **My access** | Shows which groups and regions the user belongs to and what data they can query |
| **Chat** | Ask questions in everyday language, including follow-ups such as *"and the month before?"* |
| **Clear answers** | Summary, results table, a chart where it helps, and a "Show SQL" option for anyone who wants to check the query |
| **Clarifying questions** | If a request could mean several things, the assistant asks first |
| **Download** | Export any result to CSV. Exported files are protected against a known spreadsheet-formula attack |
| **Saved chats** | Past conversations are kept and can be reopened or continued. Reopening shows the saved result with its date and does not re-run the query |
| **Remove from my view** | Users can hide a chat from their own list. The screen states plainly that administrators can still see it |
| **Feedback** | Thumbs up or down on every answer, which helps improve quality |

### 5.2 For administrators

**People and access**

| Feature | What it means |
|---|---|
| **User management** | Invite, deactivate, reactivate or remove users. Removal blocks sign-in but keeps their history for audit purposes |
| **Groups and regions** | Add users to groups and choose which regions each group can see. Changes take effect on the user's next question |
| **Demo users** | Create ready-to-use demonstration accounts, and reset all of them with one click without touching real accounts |
| **View as user** | Run a question with another user's permissions to check what they would see. The log records both the administrator and the user |
| **Safeguards** | Administrators cannot remove or demote themselves, and the last administrator cannot be removed, so the system is never left without one |

**Data and definitions**

| Feature | What it means |
|---|---|
| **Data forms** | Add, edit and delete business records through forms. The AI assistant can never change data |
| **Business glossary** | Maintain the definitions the assistant uses, such as *"Revenue = completed orders only; excludes refunds and cancellations"*. This keeps answers consistent with how the business measures things |

**Oversight**

| Feature | What it means |
|---|---|
| **Activity log** | Every question, answer, query, download and admin change, filterable by user, date and outcome |
| **All chats** | Read any conversation, including ones users have hidden |
| **Active users** | Who has been active in the last five minutes |
| **Access-control status** | A read-only view confirming that data protection is switched on for every table |
| **Protection demo** | A switch that shows what happens when protection is off. It works only on one table of made-up sample data, never on real data |
| **System health** | Database connections, slow queries, storage used and performance, refreshed every 20 seconds while the page is open |

### 5.3 AI assistant monitoring and diagnostics

These features let administrators see what the assistant is doing and find out why something went wrong.

**Agent monitor:** a feed of recent questions, updated every 20 seconds while open, showing:
- who asked and what they asked,
- whether it succeeded, was blocked, or failed, and why,
- how many steps and retries it took, how long it took, and how much AI capacity it used.

Opening any entry shows a **step-by-step timeline**: each time the assistant looked at the data structure, each query it tried, any query the safety check blocked, any retry, and any error.

**Reference IDs:** when a user hits a problem, they see a short message with a reference ID. An administrator can enter that ID to open the exact run behind it.

**Agent diagnostics:** figures for any chosen period, filterable by user and type of error:

| Figure | Business question it answers |
|---|---|
| Success, blocked and failure rates | Is the assistant reliable? |
| Typical and slowest response times | Is it fast enough? |
| Average steps and retries per question | Is it struggling with certain questions? |
| Most common errors and blocked-query reasons | What should we fix first? |
| Self-correction rate | How often does it recover from its own mistakes? |
| AI provider rate limits hit | Do we need a higher service tier? |
| AI usage per day and per user | What is driving cost? |
| Thumbs-down rate | Are users happy with the answers? |

Every figure links to the questions behind it. A failed question can be re-run with the original user's permissions to confirm a fix. Re-runs are read-only and logged.

---

## 6. Security and privacy

Security is built into the product's design, not added afterwards.

| Principle | What it means for the business |
|---|---|
| **The database enforces access** | Permissions are checked by the database on every query. Even if the AI made a mistake or was manipulated, it could not return rows the user is not allowed to see |
| **The AI is read-only** | The assistant cannot create, change or delete data, for anyone, administrators included |
| **Every query is checked** | Before a query runs, a safety check confirms it only reads approved tables and uses approved functions. Anything else is rejected |
| **Permissions re-checked every time** | Before each question, download or admin action, the system confirms the user is still active and still has that role. A deactivated user is blocked on their next action |
| **Separate system accounts** | The AI, the main application and the admin tools each connect to the database with their own limited account |
| **Stored data is not trusted** | Text inside the data is treated as information, never as instructions to the assistant |
| **Complete, permanent audit trail** | The activity log and the assistant's step records cannot be edited or deleted by the application. If an activity record cannot be saved, the answer is not shown |
| **No secrets in logs** | Passwords, keys and connection details are never stored in logs or monitoring data |
| **Transparency with users** | At first sign-in, users are told that administrators can read their chats |
| **Nothing is silently deleted** | Chats are never deleted by the app. "Remove from my view" only hides them from the user |
| **Admin two-step verification** | Administrators can be required to use an authenticator app. This must be switched on before real data is used |

---

## 7. What is not included in the first version

- The AI assistant changing data (it is read-only by design)
- Users uploading their own databases
- Multiple separate organizations in one installation
- A mobile app (the web app works in mobile browsers)
- Scheduled or emailed reports
- Staying signed in after refreshing the browser (users sign in again; this was accepted for the first version)
- Seeing questions while they are still running (the monitor shows each question once it finishes)

---

## 8. Decisions needed from the business

These must be settled **before real users or real company data** are introduced:

| Decision | Why it matters |
|---|---|
| **Data retention period** | Everything is currently kept indefinitely, which may not be lawful in every jurisdiction |
| **Process for privacy deletion requests** | Individuals may have a legal right to have their data removed |
| **Move to a paid AI service tier** | On Google's free tier, Google may use submitted content to improve its products, so only made-up data can be used until this changes |
| **Company email service** | The built-in email reaches only the project team and sends at most 2 emails an hour. Inviting real users needs a proper email service |
| **Admin two-step verification** | Must be switched on before real data is used |
| **Backups** | A backup plan must be agreed and in place |
| **Hosting plan** | Free database hosting may pause after about a week of low use and is limited to 500 MB. A paid plan avoids this |

---

## 9. Delivery plan

The product is built in five stages. Each one ends with testing and a review before the next begins.

| Stage | Delivers | Proven when |
|---|---|---|
| **1. Foundation** | Database, sample data and access rules, before any AI | North and South users see different, correct sales totals; users with no access see nothing |
| **2. Sign-in and access** | Login, password reset, user and admin roles | Ordinary users cannot reach admin functions; deactivated users are blocked immediately |
| **3. AI assistant** | Question answering, the query safety check, step-by-step recording | At least 27 of 30 test questions answered correctly, and **zero** cases of anyone seeing data they should not |
| **4. User dashboard** | Chat screen, saved chats, downloads, feedback | Chats survive sign-out; users cannot open each other's chats; exports match the screen |
| **5. Admin dashboard and launch** | User management, oversight, monitoring, diagnostics, deployment | The full demonstration works on the live system |

**Quality gate:** any case of a user seeing data outside their permissions stops the project until it is fixed.

---

## 10. How success is measured

- **Accuracy:** at least 90% of test questions answered correctly (27 of 30).
- **Data protection:** zero access leaks, in testing and in production.
- **Reliability:** success and failure rates tracked in the diagnostics dashboard.
- **Speed:** response times tracked, with slow questions flagged.
- **Satisfaction:** thumbs-up and thumbs-down rates tracked over time.
- **Cost control:** AI usage per user and per day visible, with a daily limit of 50 questions per user.

---

## 11. Risks and how they are handled

| Risk | How it is handled |
|---|---|
| The AI gives a wrong number | Every answer shows its query for checking; business definitions are managed centrally; thumbs-down feedback and diagnostics show weak spots |
| A user sees data they shouldn't | Access is enforced by the database, not the AI; tested before every release; any leak blocks release |
| Someone tries to trick the AI | Queries pass a strict safety check; the AI cannot change data; text inside the data is never treated as instructions |
| Costs grow unexpectedly | Per-user daily limits, a cap on steps per question, and usage reporting |
| The AI service is busy or unavailable | Brief automatic retries, then a clear message to the user; these events are tracked in diagnostics |
| Privacy or compliance exposure | Made-up data only until the paid tier and retention policy are in place; full audit trail; users informed at first sign-in |

---

## 12. Glossary

| Term | Meaning |
|---|---|
| **AI assistant** | The software that turns a plain-English question into a database query and summarizes the result |
| **Query / SQL** | The precise instruction used to fetch data from the database |
| **Group** | A set of users who share the same data access |
| **Region** | A sales area; access to data is granted per region |
| **Row-level security** | A database feature that filters every result to the rows a user is allowed to see |
| **Activity log** | The permanent record of everything done in the system |
| **Run** | One question and everything the assistant did to answer it |
| **Reference ID** | A short code shown with an error, used by administrators to find that exact run |
| **Synthetic data** | Realistic but made-up data, used for demonstration and testing |
