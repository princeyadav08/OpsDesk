# OpsDesk — Blueprint v2

Status: Phase 1 chal raha hai. Din 1 poora (2026-12-12). UI decisions final (2026-12-13). Din 2 poora (2026-12-16). Din 3 poora (2026-12-18). Din 4 poora (2026-12-18). Din 5 poora (2026-12-18). Din 6 poora (2026-12-19). Din 7 poora (2026-12-19). Din 8 poora (2026-12-21). Din 9 poora (2026-12-21). Din 10 poora (2026-12-22). Din 11 poora (2026-12-24). Din 12 se 18 poore (2026-12-26 se 2026-12-30): sign-in limit, idle sign-out, Settings, Company settings, Unlock, backup, CI (GitHub Actions). Agla: server install guide; password reset aakhir mein
Owner: Prince Yadav
Rakhne ki jagah: project ke andar `docs/BLUEPRINT.md`

Yeh ek living document hai. Roz kaam ke baad "Progress Log" aur zarurat padne par "Decision Log" update hoga. Har badlav ke baad `git commit`.

---

## 1. Project Identity

- Naam: OpsDesk
- Type: IT Support and Infrastructure Operations Platform
- Language: Python (backend aur automation)
- Framework: Django, modular monolith (microservices nahi)
- Database: PostgreSQL (SQLite sirf local learning ke liye)
- Long-term path: IT Support -> Linux/System Administration -> Cloud Engineering
- Purana college project: bilkul untouched. Uska code bina audit ke copy nahi karna.

## 2. Development Rules

1. Ek step, phir test, phir agla step.
2. Har file ka poora path aur poora code.
3. Har important command ka kaam samjhana.
4. Koi bhi destructive badlav backup ke bina nahi.
5. Bina verify kiye kisi feature ko "complete" nahi kehna.
6. Bina testing ke "production ready" nahi kehna.
7. Unnecessary technology aur dependencies nahi.
8. Commit chhote aur roz.

## 3. Locked Decisions (baad mein badalna mushkil, isliye abhi fix)

| ID | Decision | Kyun |
|----|----------|------|
| D1 | Custom User model (`accounts.User`), pehle migrate se pehle | Baad mein badalna bahut mushkil |
| D2 | Multi-organization: har organization-owned record mein `organization` field, aur ek common base model jo hamesha usi organization ka data filter kare | Data isolation, baad mein jodna dard deta hai |
| D3 | Roles pehle simple: Membership table mein ek `role` field. Alag `permissions` table baad mein, zarurat par | Over-engineering se bachna |
| D4 | Ticket ID har organization ke liye alag (OPS-1001, OPS-1002...) | Professional, per-org numbering |
| D5 | Database mein time UTC; dikhate waqt Asia/Kolkata | Timezone bugs se bachna |
| D6 | Server monitoring agent-based: har server par chhoti Python script, secret token ke saath metrics push karti hai | Simple, secure, SSH access nahi chahiye |
| D7 | Server par sirf pehle se approved scripts chalengi, har run ka audit log. Koi bhi arbitrary command nahi | Security risk |
| D8 | Cloud (AWS) keys database mein plain text nahi. Read-only IAM role, encrypted secrets | Security |
| D9 | Backup aur GitHub Actions (tests) shuru se, Phase 1 mein | Late karne se risk |
| D10 | Django LTS version, exact versions `requirements` mein pinned | Baar-baar upgrade nahi |
| D11 | Chhoti settings (SLA times, categories, priorities) database mein, admin panel se badalne layak. Secrets `.env` mein | Code edit aur redeploy kam |
| D12 | Design code alag: saare rang, font, spacing sirf `static/css/tokens.css` mein (CSS variables). Templates aur Python code mein koi hardcoded rang ya inline style nahi. Naya look = sirf `static/css/` badalna | Design badalne se baaki code par asar na pade |
| D13 | Theme aur accent switch: `<html data-theme="light/dark" data-accent="green/gold/blue">`. Default light + green. Dark = poora kala (night mode). Choice browser mein yaad rahti hai (`static/js/theme.js`) | Teen accent aur do theme, bina code badle |

## 4. Technology Stack

**Abhi (Phase 1-2):** Python, Django (LTS), Django templates (HTML/CSS/JS), PostgreSQL, Git + GitHub, Pytest, GitHub Actions.

**Baad mein (zarurat par):**

| Technology | Kab |
|-----------|-----|
| Django REST Framework | Jab agent ya external tools ko API chahiye |
| Redis + Celery | Phase 3 (email, reports, scheduled jobs). Email bhejna shuru se alag function mein rakho |
| Django Channels | Optional, live updates chahiye to; pehle refresh/polling |
| Docker | Phase 6 (ya jab deployment plan ho) |
| Nginx + Gunicorn | Production deployment |
| Locust | Load testing, Phase 3 |
| Prometheus/Grafana | Phase 6, advanced |

## 5. Roles

1. Super Admin: poore platform ka control
2. Organization Admin: apni company ke users, teams, settings, assets
3. IT Manager: tickets assign, SLA aur team performance
4. IT Technician: assigned tickets, assets
5. Employee: apne tickets banana aur dekhna
6. Auditor/Viewer: read-only reports aur logs

Rule: button chhupana security nahi. Har sensitive kaam ka permission backend par check hoga.

## 6. Database Entities

**Phase 1:** organizations, users, memberships (role), audit_logs

**Phase 2:** teams, tickets, ticket_comments, ticket_history, sla_policies, assets, asset_assignments, knowledge_articles, notifications

**Phase 3-5:** servers, monitoring_metrics (retention rule: 30 din baad delete ya summarize), alerts, backup_records, integrations

Har organization-owned table mein `organization` field aur proper index.

## 7. Folder Structure

```text
OpsDesk/
├── manage.py
├── requirements/        (base.txt, development.txt, production.txt)
├── config/              (settings/, urls.py, asgi.py, wsgi.py)
├── apps/
│   ├── accounts/
│   ├── organizations/
│   ├── tickets/
│   ├── assets/
│   ├── knowledge/
│   ├── notifications/
│   ├── monitoring/
│   ├── reports/
│   ├── audit/
│   └── integrations/
├── templates/           (base.html, components/ = sidebar, header, chips jaise chhote tukde)
├── static/
│   ├── css/             (tokens.css = sirf rang/font/spacing, base.css, components.css)
│   ├── js/              (theme.js = theme/accent switch)
│   └── images/
├── tests/
├── scripts/             (backup, restore, helpers)
├── deployment/
├── docs/                (BLUEPRINT.md yahin)
├── .env.example
├── .gitignore
└── README.md
```

Har app mein: models, services, views, urls, permissions, tests alag.

**Design ka niyam (D12):** `tokens.css` mein sirf variables (`--bg`, `--surface`, `--accent`...). `base.css` aur `components.css` sirf in variables ko use karte hain. Templates sirf CSS classes lagate hain. Isliye poora look badalna ho to sirf `static/css/` ki files badlengi.

## 8. Security Rules

- Organization-level data isolation, har query mein.
- Backend permission checks.
- Password rules aur login attempt limit. 2FA baad mein.
- Secure cookies, CSRF, HTTPS (production).
- Secrets sirf `.env` ya secret manager mein, kabhi Git mein nahi.
- Audit log: login, user create/change, role change, ticket assign, server script run.
- File uploads (ticket attachments): size aur type limit.

## 9. Phase 1 Plan (din-wise, andaza)

Din ka matlab roughly 6-7 ghante ka kaam. Sab estimates hain, tumhari speed ke hisaab se badlenge.

| Din | Kaam | Test / Check |
|-----|------|--------------|
| 1 | Folder, venv, Django LTS install, `accounts` app, Custom User, admin login, Git init | `/admin` login chalta hai |
| 2 | Settings split (base/dev/prod), `.env`, `.gitignore`, `requirements`, README | `runserver` bina error |
| 3 | PostgreSQL install, Django se connect, migrate | Admin PostgreSQL par chalta hai |
| 4 | `organizations` app: Organization, Membership (role) | Admin mein org aur membership banti hai |
| 5 | Organization-scoped base model aur manager | Test: Org A ka user Org B ka data nahi dekhta |
| 6 | Login, logout, password reset pages, `base.html` + `tokens.css` + `theme.js` (light/dark, 3 accent) | Pages chalte hain, theme switch chalta hai |
| 7 | Role check (decorator/mixin) | Test: Employee admin page nahi khol sakta |
| 8 | User management pages (organization ke andar user banana, role dena) | Test pass |
| 9 | `audit` app: AuditLog model aur helper, login aur user changes log (login/logout ka time bhi yahin, website ke liye) | Log entries banti hain |
| 10 | Test cleanup, security settings, GitHub Actions mein tests | CI green |
| 11 | PostgreSQL backup script (`pg_dump`) aur restore test | Restore se data wapas aata hai |
| 12 | Review, bugs fix, Phase 1 acceptance check | Neeche ki checklist |

**Phase 1 Acceptance Checklist**

- [ ] Login/logout/password reset kaam karte hain
- [x] Do organizations ka data alag hai (test pass)
- [x] Roles backend par enforce hote hain (test pass)
- [x] Audit log important actions record karta hai
- [ ] Sab tests pass, CI green
- [x] Backup ban aur restore ho chuka hai
- [ ] Koi secret Git mein nahi

## 10. Baaki Phases (summary, badal sakte hain)

- **Phase 2 - IT Support Platform:** dashboard, tickets, assignment, comments, history, SLA, notifications, assets, knowledge base, reports.
- **Phase 3 - Reliability:** Redis, Celery, indexing, query optimization, pagination, rate limiting, error monitoring, automated backups, load testing.
- **Phase 4 - Linux/SysAdmin:** server registration, agent, CPU/RAM/disk/uptime, log collection, approved scripts, alerts.
- **Phase 5 - Cloud:** AWS EC2, S3, IAM visibility, VPC, CloudWatch, cloud backups.
- **Phase 6 - Production:** Docker, CI/CD, scaling, advanced monitoring, security testing, disaster recovery.

## 11. Abhi Nahi Banana

Microservices, Kubernetes, AI chatbot, unrestricted server command execution, multi-region, billing, mobile app.

## 12. UI Decisions (2026-12-12 / 13)

Mockup: claude.ai par "OpsDesk UI mockup" (Design artifact). Isme sample data hai.

**Look (final):**
- Layout: left sidebar + upar header + beech mein content. Professional aur saaf, bhari animation nahi.
- **Default: light theme + green accent.** Gehra hara sidebar, cream background, safed cards.
- **Night mode:** poora kala (`#000`), jahan safed tha wahan kala. Switch se badalta hai.
- **Accent options (teeno rakhe):** green (default), gold, blue.
- Status/priority rang: Critical laal, High narangi, Medium peela, Low/Open neutral, In progress accent rang, Resolved hara.
- Fonts: Inter (text) aur Space Grotesk (headings).

**Phase 1 ke screens:** Login, Dashboard (gintiyan, line chart, recent activity, recent tickets), Tickets list (tabs, filters, checkbox, pagination), Ticket detail (chat jaisa conversation + status/assignee panel), Users (admin).

**Phase 1 menu:** Dashboard, Tickets, Users. Assets, Reports, Knowledge base baad mein jodenge (menu mein ek item badhega bas).

**Ticket chat:** Phase 1 mein ye ticket comments hai (message bhejo, page refresh par dikhta hai). Live chat (bina refresh) baad mein Django Channels se, Phase 3 ke baad.

**Reference:** Dribbble ke helpdesk designs se sirf layout ka idea liya (tabs, filters, status tags, ticket chat). Kisi ka design copy nahi karna.

**Abhi nahi:** workflow/automation builder, AI agent screens, 3D effects (landing page par Phase 6 mein sochenge).

**Design colour values:** `static/css/tokens.css` mein (mockup ke exact values).

## 13. Load Test Targets (proposed, verified nahi)

100 virtual users, 15-30 minute, 99%+ success, p95 500 ms ke andar, zero unhandled critical errors, zero cross-org access, backup restore tested. 100 users ka pass hona 10,000 users ka proof nahi.

## 14. Open Decisions (jo abhi decide hona baaki hai)

- [ ] SLA business hours ya 24x7?
- [ ] Deployment target: laptop, VPS ya AWS EC2 free tier?
- [ ] Ticket creation email se hogi ya sirf web se?
- [x] Har company ka apna alag server/deployment hoga (data company ke system se bahar kabhi nahi jayega). Faisla (2026-12-18): D2 rakha, `organizations` table bani. Alag server hone par bhi baad mein jodna dard deta hai.
- [ ] College submission/demo ki date kya hai? (basic tickets flow kab tak chalna chahiye)
- [ ] Demo milestone: Din 8 ke baad basic tickets (banana, list, detail + comments, status/assign, dashboard counts) pehle banana, audit aur backup uske baad? (proposed, tumhara faisla baaki)
- [ ] GitHub repo `princeyadav08/OpsDesk` 30 Dec ko Public dikha (GitHub API), jabki plan Phase 1 poori hone tak Private ka tha. Prince ka faisla baaki: Private karna ya jaan-boojhkar Public rakhna. History mein koi `.env` ya asli secret nahi mila; sirf Din 1 ki purani `django-insecure-...` dev key (`dbdbc68`, `f3bc705`) aur personal Gmail commit email

## 15. Progress Log

| Date | Kya hua | Test hua? | Notes |
|------|---------|-----------|-------|
| 2026-12-11 | Blueprint v2 bana; Din 1 ke setup commands diye gaye | Abhi nahi | Admin login verify hona baaki |
| 2026-12-11 | Side kaam: purane college project (Flask) ka security cleanup, repo Private kiya, naya clean public repo `office-support-desk` (MIT) bana | Haan, 23 checks pass; fresh clone mein koi secret nahi | Render par env variables aur naya Gmail App Password set karna aapka kaam |
| 2026-12-12 | Din 1 poora: venv, Django 5.2.20 (LTS), project `config`, `apps/accounts` + Custom User, migrate, superuser, `/admin` login, `.gitignore`, `requirements/base.txt`, pehla commit, GitHub par push (repo `princeyadav08/OpsDesk`, Private) | Haan: `manage.py check` no issues; admin login chala (log mein POST 302 + GET 200); GitHub par venv/db nahi | Git email personal Gmail hai (repo public karne se pehle dobara soch lena) |
| 2026-12-13 | UI mockup final: light+green default, night mode kala, 3 accent; design alag rakhne ka niyam (D12, D13); `tokens.css` aur `theme.js` ka draft bana | Mockup dekha, code abhi nahi chala | Din 2 abhi baaki |
| 2026-12-16 | Din 2 poora: `config/settings/` mein base/dev/prod, `config/env.py` (chhota `.env` loader, koi naya package nahi), `.env` (git se ignore) + `.env.example`, nayi SECRET_KEY (purani key repo history mein hai, use ab kabhi use nahi karna), `manage.py` dev settings par aur `wsgi.py`/`asgi.py` prod settings par, `.editorconfig`, `static/css/tokens.css` + `static/js/theme.js`, `README.md`, `docs/BLUEPRINT.md` | Haan. `manage.py check` no issues. `check --deploy` (prod) sirf HSTS ki ek warning, jaan-boojhkar. Bina key ya bina hosts ke saaf error. `runserver`: rocket page (DEBUG=True), admin login: galat password reject, sahi password accept | Branch `day2-settings`; commit aur `main` mein merge baaki tha jab ye likha gaya |
| 2026-12-16 | Din 3 poora: PostgreSQL 18.7 (EDB installer), database `opsdesk`, alag user `opsdesk_app` (superuser nahi; `CREATEDB` sirf tests ke liye), `psycopg[binary]` 3.3.10 (`requirements/base.txt` mein pinned), `DATABASES` PostgreSQL par (password sirf `.env` ke `DJANGO_DB_PASSWORD` mein, koi default nahi), 19 migrations, naya superuser, `.env.example` aur README update, PostgreSQL sirf `localhost` par sunta hai | Haan. `showmigrations` ke baad `migrate`: 19 OK. `psql \dt`: 10 tables, Owner `opsdesk_app`. Admin login: galat password reject, sahi accept. Port 5432 sirf 127.0.0.1 aur ::1; restart ke baad bhi Django judta hai | Pehla install adhura raha (rollback), uninstaller se hatakar dobara kiya. Purana adhura folder `C:\Program Files\PostgreSQL\18_old_attempt` side mein rakha hai (baad mein hata sakte ho). Login attempt limit abhi nahi (Din 10) |
| 2026-12-18 | Din 4 poora: app `apps/organizations`, models `Organization` (name, slug, is_active) aur `Membership` (user, organization, role, is_active; 5 roles), admin registration, migration `0001_initial`, 5 automatic tests | Haan. `check` OK, `migrate` OK. `psql \d organizations_membership`: 6 columns, unique constraint aur 2 foreign keys. Admin mein 2 companies, ek user dono mein alag role (DB mein `org_admin` aur `employee` dikha), duplicate membership roki gayi. `manage.py test apps.organizations`: 5 tests OK (`test_opsdesk` bana aur hata) | Abhi sirf admin hai, koi login page nahi. Cross-company data isolation ka test Din 5 mein. Test data (Acme Corp, Globex Ltd) sirf local dev database mein hai, Git mein nahi |
| 2026-12-18 | Din 5 poora: `apps/organizations/models.py` mein `organizations_of(user)`, `OrganizationQuerySet` (`for_organization`, `for_user`), abstract `OrganizationOwnedModel` (tickets aur devices ke liye), `Membership` par naya manager, 10 nayi isolation tests | Haan. `check` OK, `makemigrations --check`: No changes detected (database mein koi badlav nahi). `manage.py test apps.organizations`: 15 tests OK (10 naye). Acme ka user Globex ka data nahi dekhta; inactive membership, inactive company, inactive user, anonymous aur bina-membership superuser ko kuch nahi dikhta | Abstract `OrganizationOwnedModel` ka apna test pehle asli model (tickets) ke saath hoga; abhi isolation `Membership` par test hui. Superuser ko company records ka automatic access nahi |
| 2026-12-19 | Din 6 poora: login aur logout (`/login/`, `/logout/`), `templates/base.html` + `app_base.html` + components (sidebar, theme switch, logo), `static/css/app.css` (sirf `var(--...)`, koi hard-coded rang nahi), dashboard `/` (sirf login ke baad: company, tumhara role, team table), context processor `current_membership`, `tokens.css` mein spacing/size tokens, 12 nayi tests | Haan. `check` OK. `manage.py test apps.accounts`: 12 tests OK; poora `manage.py test`: 27 tests OK. Browser mein dekha: login page (Night + Gold), galat password par laal alert aur username bacha raha, sahi login ke baad dashboard (Acme Corp, Organization Admin, 1 team member, team table), theme switch login aur dashboard dono par chalta hai (Light/Night aur green/gold/blue). Logout ki 2 tests: POST se session khatam, GET par 405 | Password reset abhi nahi (login page par forgot-password link nahi). Login attempt limit Din 10 mein. Company badalne ka UI (switcher) abhi nahi; session ke zariye logic aur tests tayyar hain. Temporary `/theme-check/` page hata diya |
| 2026-12-19 | Din 7 poora: app `apps/tickets`: `Ticket` (company ke hisaab se alag, ID OPS-1001 se, status, priority, requester, assignee) aur `TicketComment`, migration `0001_initial`, admin (comments ke saath), 24 nayi tests | Haan. `check` OK, `migrate` OK (`tickets.0001_initial`). `manage.py test apps.tickets`: 24 tests OK; poora `manage.py test`: 51 tests OK. Admin mein Acme aur Globex ka ek-ek ticket, dono ka ID OPS-1001 | Numbering company ki row lock karke hoti hai (do log ek saath ticket banayein to bhi alag number). Abstract `OrganizationOwnedModel` ab asli model (`Ticket`) par test ho gaya. Ticket ke pages (list, form, detail) Din 8 mein |
| 2026-12-21 | Din 8 poora: Tickets ke pages: list (status tabs, search, priority filter, 15 per page), New ticket form, ticket detail (conversation aur reply), Manage panel (status, priority, assignee), role niyam `apps/tickets/access.py`, sidebar mein Tickets, `app.css` mein tickets ke styles, 65 nayi tests | Haan. `check` OK. `manage.py test apps.tickets`: 89 tests OK; poora `manage.py test`: 116 tests OK. Browser mein dekha: tickets list (priority filter, tabs ki ginti), naya ticket banate hi uska detail page khulna (Employee ke login se, OPS-1002), ticket detail par reply box aur technician ko Manage panel dikhna, aur theme refresh ke baad bhi bacha rehna. Browser mein abhi baaki: reply bhejna, status aur assignee badalna, closed ticket par reply box ka hat jana (yeh automatic tests se pakke hain) | Technician ko company ke saare tickets dikhte hain (sirf assigned nahi). Status ya assignee kab aur kisne badla ka record (ticket history) abhi nahi, Phase 2. Employee aur IT Technician ke login se browser mein dekha (22 Dec, Din 9); auditor ke login se abhi nahi dekha, uske niyam automatic tests se pakke hain |
| 2026-12-21 | Din 9 poora: dashboard par asli ginti (Open, In progress, Resolved, Closed; har card ticket list ke filter se juda) aur 5 sabse naye tickets, Team table sirf IT side ko; Users page `/users/` (sirf Organization Admin): list, user banana, role badalna, on/off, doosre ka password set karna; sab ke liye Change password `/password/`; `apps/organizations/forms.py`, `views.py`, `urls.py`; 49 nayi tests | Haan. `check` OK. `manage.py test apps.accounts apps.organizations`: 76 tests OK; poora `manage.py test`: 165 tests OK. Pehli baar mein ek test fail hui (admin khud ko demote kare to redirect galat tha); view aur test theek ki gayi, dobara sab OK. Browser mein dekha (21 Dec): Admin ke dashboard par asli ginti (Open, In progress, Resolved, Closed), recent tickets, Team table, Users page (apni row par (you)), menu mein Users aur Change password. Employee ke login se: sirf apne tickets, Team table aur Users menu nahi, naya ticket banana. IT Technician ke login se: company ke saare tickets, Manage panel, Users menu nahi. Employee ka naya ticket admin ke dashboard par turant Open ginti mein aaya | Browser mein abhi baaki: Employee ke login se `/users/` par 403, Users page ke Add user form se naya user (galat password ka error bhi), aakhri admin ka error, Set a new password, Change password submit; yeh sab automatic tests se pakke hain par aankh se dekhna baaki. Role Membership par hota hai: `/admin` mein sirf User banane se company nahi milti, Membership bhi jodni padti hai (Users page dono ek saath karta hai). Passwords sirf admin ke form mein likhe jate hain, chat ya code mein kabhi nahi. Company se hataya hua banda login kar sakta hai par company nahi dikhti (account band karna baad mein). Forgot-password (email se) abhi nahi |
| 2026-12-22 | Din 10 poora (demo ke liye): dashboard par 3 graph (By status, By priority, Raised in the last 7 days), bina kisi chart library ya internet ke (inline SVG); har 15 second mein bina reload ke apne aap badalte hain (`/dashboard/stats/` JSON, `static/js/dashboard.js`); naya ticket aaye to note aata hai; IT staff ke liye cards "Unassigned (still active)" aur "Assigned to me (still active)"; ticket list ke naye filters `?status=active` aur `?assignee=none|me`; `python manage.py seed_demo --organization <slug> --count N` (sample tickets, `--delete` sirf unhi ko hatata hai); Din 10b: ek hi browser mein doosra login hone par purana dashboard tab refresh rok deta hai; 37 nayi tests | Haan. `check` OK. Poora `manage.py test`: 202 tests OK (tumhari machine par). Commits `956cbc2` (Din 10) aur `7c60fbc` (Din 10b), main par push. Browser mein dekha (22 Dec): admin dashboard par teeno graph aur workload cards, ginti aapas mein match (status ka jod = priority ka jod = ticket list ka All), Employee (Rahul2010) ke dashboard par sirf apne tickets ke graph, "Live - updated" ka time badalta hua, naya ticket (OPS-1043) banane par dusre tab mein bina reload "A new ticket arrived" note, 40 sample tickets list mein; tumne bataya ki Unassigned card se filtered list khuli aur ticket assign karne par woh list se hat gaya | Browser mein abhi baaki: Din 10b ka message (purane tab par "You signed in as someone else in another tab"), "Assigned to me" card ka click, aur Din 8 aur 9 ke purane points (Add user form, `/users/` par 403, password pages, reply bhejna, status aur assignee badalna, auditor login). Ek hi browser ke saare tabs ek login share karte hain (cookie), isliye demo mein har role alag browser ya Private window mein kholo. Sample tickets ki ID aur date ka order mila-jula dikhta hai (dates random hain; sirf sample data ka cosmetic issue). Password ka kaam (reset waghera) demo ke baad |
| 2026-12-24 | Din 11 poora: Activity log. Naya app `apps/audit` (`AuditEvent`, sirf jodna, badalna nahi): sign-in, sign-out, galat password, ticket banna, status / priority / assignee badalna, reply, user banna, role badalna ya band karna, admin ka password set karna, apna password badalna record hote hain (kaun, kab, kya, kahan se). Naya page `/activity/` (sidebar mein Activity; sirf Organization Admin aur Auditor, sirf apni company, read-only; tabs All / Sign-ins / Tickets / Users, 25 per page). Ticket page par History card. `/admin` mein Audit events sirf dekhne ke liye. 81 nayi tests. Din 11b: README naye sire se (product ka explanation, roles table, pehli company banane ke steps, demo data, production readiness table, license All rights reserved). Din 11c: `seed_demo` ab sample tickets purane se naye order mein banata hai, isliye purani date = chhota ID; 1 nayi test | Haan. `check` OK; `makemigrations --check`: No changes detected (migration `apps/audit/migrations/0001_initial.py` commit mein hai); poora `manage.py test`: 283 tests OK (Din 11), phir 284 tests OK (Din 11c), tumhari machine par. Commits `873afb9` (Din 11), `9d9cd65` (README), `79597c5` (seed order), main par push. Browser mein dekha (24 Dec, photos): admin ke sidebar mein Activity, page par "Signed in" (Rahul2010, Tina Yadav) aur "Failed sign-in" (Rahul2010, galat password) ki lines, From 127.0.0.1; IT Technician (Tina) ke sidebar mein Activity link nahi; `/admin` mein Audit events par sirf View. Tumne bataya ki alag-alag browser mein kholne aur refresh karne par koi clash nahi aaya, aur yeh bhi ki baaki points (ticket page ka History card, Users tab ke events, Employee ko `/activity/` par 403) bhi proper chal rahe hain; alag-alag photo ya output nahi aaya | Din 8, 9, 10 ke purane browser points ke liye tumne 23 Dec ko bataya "sari testing ho gayi" (har point ka alag result nahi aaya). Auditor login browser mein alag se abhi bataya nahi. `/admin` ka Audit events kisi company ke records bhi dikhata hai (platform admin ke liye). Activity ka IP sirf seedha connection ka address hai; Nginx jaise proxy ke peeche asli IP ke liye trusted-proxy setting production guide mein aayegi. Password reset, login attempt limit, CI aur backup abhi baaki |
| 2026-12-26 | Din 12 poora: sign-in limit. 5 galat password par us account par 15 minute ka lock (`LOGIN_MAX_FAILURES`, `LOGIN_LOCK_MINUTES`); `apps/accounts/lockout.py`, sign-in backend aur form, User par 3 naye fields (`failed_login_count`, `last_failed_login`, `locked_until`), `/admin` mein Sign-in limit fieldset; Activity log mein Failed sign-in, Account locked, Sign-in blocked | Haan. `check` OK; 30 nayi tests; `makemigrations --check` clean; Din 13 ke saath poora `manage.py test`: 338 tests OK, tumhari machine par. Browser (photos): locked ka message, Failed sign-in x5, Account locked aur Sign-in blocked rows; baaki Din 12 ke points tumne 28 Dec ko dekhe aur bataya sab theek chal raha hai | Commit `fe962ac` (Din 12 + 13 saath). Sirf us ek account par lock lagta hai, IP par nahi (IP wali limit server install ke saath, trusted-proxy ke baad). Locked ka message batata hai ki username maujood hai: use kar liya, kyunki asli log ko pata chalna chahiye ki kyun nahi khul raha |
| 2026-12-26 | Din 13 poora: idle sessions. `last_activity` har click par (ek minute mein ek baar likhta hai; dashboard ka apne-aap refresh activity nahi ginta), `IdleSessionMiddleware`, command `close_idle_sessions`; default 60 minute bina activity ke auto sign-out (`OPSDESK_IDLE_MINUTES`, 0 = band); Activity mein "Session ended" ("Closed after N minutes without activity (time shown = last activity)") | Haan. 24 nayi tests; 338 tests OK (Din 12 ke saath). Browser (photo, 27 Dec): Session ended row aur Users page ka Last active column | Server ko tab band hone ka exact pal nahi pata chalta, isliye sign-out ka time "aakhri activity" ka dikhta hai. Command ek scheduled job ke liye hai (cron / Task Scheduler), install guide mein aayega |
| 2026-12-27 | Din 14 poora: personal Settings page `/settings/` (har insaan ka apna): Light/Night, Green/Gold/Blue, alert beep (default band), live refresh on/off; DB mein `UserPreference`; theme buttons sidebar aur login se hata diye | Haan. `check` OK; 26 nayi tests; migration `accounts/0004_userpreference`; 364 tests OK, tumhari machine par (commit `5f868b4`). Browser (photos): Settings page, sidebar mein Settings link; tumne bataya ki Test sound ki awaaz aati hai aur theme save hota hai | Beep sirf tab bajta hai jab dashboard khula ho aur page par ek click ho chuka ho (browser ka niyam). WebAudio se, koi sound file ya bahari cheez nahi |
| 2026-12-28 | Din 15 poora: Company settings `/settings/company/` (sirf Organization Admin): auto sign-out minute (0 ya 5 se 1440), galat password limit (3 se 20), lock minute (1 se 1440), nayi logon ka default look; model `OrganizationSettings`; har badlav Activity mein ("Company settings changed", Settings tab); "Reset to defaults" row hata deta hai | Haan. `check` OK; 45 nayi tests; migrations `organizations/0002` aur `audit/0004`; 409 tests OK, tumhari machine par (commit `0b30446`). Tumne bataya ki set kiye time par auto sign-out chalta hai aur theme save hota hai | Jo insaan do companies mein hai use sabse sakht niyam lagta hai (kam galat password, zyada lock minute, chhota nonzero idle time). Baaki settings (SLA, notifications) tab aayengi jab woh features bane |
| 2026-12-28 | Din 16 poora: Users page par Unlock button. Locked insaan ke aage laal "Locked" aur "N min left"; Edit ke neeche Unlock; Activity mein "Account unlocked" ("Lock ended early by an admin (N min were left)") | Haan. `check` OK; 26 nayi tests; migration `audit/0005`; 435 tests OK, tumhari machine par (commit `95bf5f3`). Browser: tumne bataya ki account lock karne ke baad admin ko Unlock ka option aata hai | Sirf Organization Admin, sirf apni company ke log. Superuser aur staff par button nahi (unhe `/admin` se kholte hain); doosri company ke insaan par 404 |
| 2026-12-30 | Din 17 poora: database backup aur tested restore. Naya app `apps/backup`; commands `backup_db [--verify]` aur `restore_check [file]`; `docs/BACKUP.md` (restore ke steps ke saath); `backups/` Git se ignore | Haan, tests: `check` OK; 45 nayi tests (isme asli `pg_dump` aur `pg_restore` wale 10 tests bhi, tumhari machine par koi skip nahi hua); koi migration nahi; 480 tests OK (commit `c23e5ad`, push aur merge, `main = origin/main`). Mere sandbox mein asli PostgreSQL 16 par bhi chalaya: backup, restore, checksum, galat password, toota dump, aur data badalte waqt bhi ginti barabar. Tumhare asli database par bhi (30 Dec, output dekha): `backup_db --verify` OK (17 tables, 268 rows, backup ke waqt jaisi hi); `git status` mein `backups/` nahi dikha (ignore sahi); `OPSDESK_BACKUP_KEEP=2` ke saath 3 backup banaye to purane hat gaye aur sirf sabse naye 2 bache; `restore_check` OK; ek file ki copy mein ek akshar jodne par checksum error aaya aur nakli copy hata di | Backup abhi apne aap nahi banta (schedule server install guide mein) aur file encrypted nahi hai; ek hi disk par rakha backup disk kharab hone se nahi bachata, doosre disk par copy rakho. Phase 1 checklist ka "Backup ban aur restore ho chuka hai" isliye tick kar diya |
| 2026-12-30 | Din 18 poora: CI. `.github/workflows/tests.yml` (har push aur pull request par: PostgreSQL 18 container, PostgreSQL 18 ke tools, `check`, `makemigrations --check`, poori suite); `config/settings/ci.py` (sirf tests ke liye tez MD5 password hashing); `config/test_settings.py` (3 guard tests); `test_backup.py` mein `OPSDESK_REQUIRE_PG_TOOLS` | Haan. Tumhari machine par: `check` OK, `makemigrations --check` clean, 483 tests OK; `--settings=config.settings.ci` ke saath poori suite 59.7 second mein (pehle 362 second). GitHub par (maine khud Actions ka result padha): branch `day18-ci` aur `main` (`c49dfac`) dono run green; job kareeb 72 second, 483 tests 19 second mein, `pg_dump` 18.7 chala, backup ke asli tests skip nahi hue | Pehle branch push karke GitHub ka run dekhte hain, phir main mein merge. Is baar merge GitHub ka result aane se pehle ho gaya, par dono run green nikle. Tez hasher sirf `ci.py` mein hai; guard tests pakadte hain agar woh base, dev ya prod mein aa jaye |

## 16. Decision / Change Log

| Date | Badlav | Kyun |
|------|--------|------|
| 2026-12-11 | v1 se v2: Channels aur DRF baad mein, Redis/Celery Phase 3, backup aur CI Phase 1 mein, D1-D11 lock | Shuruaat simple rakhna aur mushkil badlav pehle fix karna |
| 2026-12-11 | Purana college project Private rakha (record); naya open-source project alag repo mein, OpsDesk se alag | Purani history mein purana password aur database tha; secrets hamesha env variables mein |
| 2026-12-12 | Folder `apps/` ke andar saare apps (`apps.accounts`); `TIME_ZONE = Asia/Kolkata` (DB mein UTC); requirements `requirements/base.txt` mein pinned | Blueprint folder structure ke hisaab se; D5 aur D10 lagu |
| 2026-12-12 | Product ka maksad: real life mein useful (chhote offices mein WhatsApp/Excel ki jagah) aur college demo mein chalkar dikhana. Phase 1 demo ke liye ticket flow zaroori | Marks chalte hue project se milte hain |
| 2026-12-13 | UI: green default, gold aur blue bhi, light default + kala night mode. D12 (design alag) aur D13 (theme switch) | Design badalna sasta rakhna; jo dekha wo pasand aaya |
| 2026-12-13 | Login/logout ka time: website ka Din 9 ke audit mein. Computer ka login/logout Phase 4 ke agent mein | Website aur computer alag cheezein hain |
| 2026-12-16 | `.env` padhne ke liye apni chhoti `config/env.py` (django-environ ya python-dotenv nahi) | Kam dependency, aur 42 checks se test hui (Windows BOM aur CRLF bhi) |
| 2026-12-16 | `SECRET_KEY` ke liye koi default nahi. `.env` ya environment mein na ho to project chalega hi nahi. Prod mein `DJANGO_ALLOWED_HOSTS` bhi zaroori | Galti se kamzor ya khali key ke saath chalna rok diya |
| 2026-12-16 | `prod.py`: https redirect, secure cookies, HSTS tabhi jab https poora chalu ho (`DJANGO_HSTS_SECONDS`) | Pehle se bandhi hui HSTS wapas nahi hoti |
| 2026-12-15 | Build order (tumhare 12-14 aur 12-15 ke faisle): Din 2 -> login/organizations/roles -> live monitoring home page v1 (Summary, Performance, Processes, System Info, Network, Disk, Settings; sirf dekhna, koi remote action nahi) -> tickets. Dev mein Channels ka InMemory layer, production mein Redis | Pichhla order (tickets pehle) isse badal gaya |
| 2026-12-15 | Privacy sabse upar: har company ka data sirf apne system par rahe. Alert par beep optional (user chalu kare tab). Monitoring 24x7 | Pichhle tools data bahar bhejte the |
| 2026-12-16 | PostgreSQL 18 (Django 5.2 ko 14 ya upar chahiye; 18 ko 2030 tak updates) aur driver `psycopg` 3 (`psycopg[binary]` 3.3.10, exact pinned) | Stable version, D10 lagu; Django docs ke hisaab se psycopg2 aage hat sakta hai |
| 2026-12-16 | Django `postgres` superuser se nahi, alag user `opsdesk_app` se chalta hai (`CREATEDB` sirf tests ke liye, production mein hatega). DB password ka koi default nahi | Galti se bhi poore server ko nuksan na pahunche; secrets sirf `.env` mein |
| 2026-12-16 | PostgreSQL sirf `localhost` par sunta hai (`listen_addresses`), aur `pg_hba` mein sirf local rules hain | Privacy: database network par khula nahi. Har company ka alag server hone par production mein dobara dekhna |
| 2026-12-18 | D2 rakha: `Organization` aur `Membership` tables bani, chahe har company ka alag deployment ho | Baad mein jodna dard deta hai; kharch sirf do chhoti tables |
| 2026-12-18 | Role `Membership` mein: org_admin, it_manager, it_technician, employee, auditor. Default role Employee (sabse kam adhikaar). Super Admin role nahi hai, wo Django `is_superuser` hai (poore platform ka, kisi ek company ka nahi) | D3: ek simple field; galti se kisi ko zyada adhikaar na mile |
| 2026-12-18 | Ek user ek organization mein sirf ek baar (database constraint `one_membership_per_user_and_organization`) | Duplicate rows database level par rukti hain; admin mein error aaya aur test se bhi pakka hua |
| 2026-12-18 | Company ka data har view mein explicit filter hota hai (`Model.objects.for_user(request.user)`), koi chhupa hua automatic filter nahi | Chhupa filter bug mein chupchaap galat data de sakta hai; explicit dikhta hai aur test karna aasan hai |
| 2026-12-18 | Superuser ko `for_user()` se company ke records ka automatic access nahi; wo platform `/admin` se chalata hai, company records ke liye Membership chahiye | Privacy sabse upar; baad mein chaho toh ek line se badal sakte hain |
| 2026-12-18 | Company ke records (`OrganizationOwnedModel`) ka foreign key `PROTECT` hai, `CASCADE` nahi | Company delete karne par uska data chupchaap delete na ho |
| 2026-12-19 | App mein koi bahari font ya CDN nahi (Google Fonts nahi), system font stack use hota hai | Privacy: koi request company ke system se bahar na jaye; page bhi tez khulta hai |
| 2026-12-19 | Login Username se hota hai, email se nahi | Django ka default; accounts abhi admin banata hai, isliye kam badlav |
| 2026-12-19 | Dashboard par sirf asli data (company, role, team), koi jhoothe numbers nahi | Demo mein jo dikhe wo sach ho; tickets aane par asli counts judenge |
| 2026-12-19 | Logout sirf POST (form ka button), GET se nahi | Django 5 ka niyam; koi link kholne se zabardasti logout na ho |
| 2026-12-19 | Session ka `organization_id` tabhi maana jata hai jab user ka us company mein active membership ho, warna pehli company (naam ke hisaab se) | Session badalkar koi doosri company ka data na dekh sake; test se pakka hua |
| 2026-12-19 | `tokens.css` mein spacing, size aur swatch tokens jode; `app.css` mein koi hard-coded rang nahi | D12 lagu: design ek hi jagah se badle |
| 2026-12-19 | Demo ke liye raftaar badhai: UI pehle, phir Tickets. Password reset, audit log, CI aur backup demo ke baad (Phase 1 ke andar hi) | Project chalkar dikhana hai; D9 hataya nahi, sirf order badla |
| 2026-12-19 | Ticket ID `OPS-<number>`; number har company mein 1001 se shuru, company ki row lock karke milta hai | D4. Do log ek saath ticket banayein to same number nahi milega; database constraint bhi rokta hai |
| 2026-12-19 | Requester aur assignee usi company ke active member hone chahiye (`Ticket.clean()`, forms aur admin mein chalta hai; seedhe code se save karne par nahi, isliye views mein ModelForm hi use hoga) | Doosri company ka banda galti se assign na ho |
| 2026-12-19 | Jis user ne ticket ya comment likha use delete nahi kar sakte (PROTECT), band karne ke liye `is_active`. Assignee delete ho to ticket bacha rehta hai (SET_NULL) | Purana record na mite |
| 2026-12-19 | `TicketComment` ka apna organization field nahi; hamesha ticket ke zariye (ticket pehle se company se filter hota hai) | Company do jagah likhne se mismatch ka khatra nahi |
| 2026-12-19 | Status (Open, In progress, Resolved, Closed) aur Priority (Low, Medium, High, Critical) abhi code mein fixed; D11 ke hisaab se DB se badalne wala baad mein | Demo jaldi chahiye; SLA aur categories Phase 2 mein |
| 2026-12-21 | Ticket ke niyam: Employee sirf apne tickets dekhta aur reply karta hai; IT Technician, IT Manager, Org Admin company ke saare tickets dekhte aur manage karte hain; Auditor saare padh sakta hai par kuch badal nahi sakta | Phase 1 ke liye saral; sab `apps/tickets/access.py` mein ek jagah, baad mein badalna aasan |
| 2026-12-21 | Jo ticket kisi ko dikhna nahi chahiye (doosre employee ka ya doosri company ka) uska address kholne par 404 aata hai, 403 nahi | Ticket ke hone ki bhanak bhi na lage |
| 2026-12-21 | Closed ticket par naya reply nahi; IT team status badalkar use dobara khol sakti hai | Band ticket par baatcheet na chale |
| 2026-12-21 | Assignee sirf us company ka active IT staff (Org Admin, IT Manager, IT Technician) ho sakta hai | Employee ya doosri company ka banda assign na ho; form aur tests dono rokte hain |
| 2026-12-21 | `Ticket.clean()` requester ko sirf ticket banate waqt check karta hai, update par nahi | Employee company chhod de to bhi uske purane tickets par IT team kaam kar sake (Din 8 mein bug pakda gaya aur test bana) |
| 2026-12-21 | Ticket ki baatcheet abhi comments hai (page refresh par dikhta hai, live nahi); history aur live chat baad mein | Demo jaldi; `ticket_history` Phase 2 mein, live chat Phase 3 ke baad (Channels) |
| 2026-12-21 | Din 9 ab dashboard ke asli counts aur Users page (admin bina `/admin` ke employee aur IT staff bana sake); audit log aur login/logout time demo ke baad | Demo mein alag-alag roles ke login dikhane ke liye Users page zaroori |
| 2026-12-21 | Users page sirf Organization Admin ke liye; baaki sab ko 403 | Company ke log wahi sambhale; tests se pakka |
| 2026-12-21 | Naya account hamesha aam user banta hai (superuser ya staff nahi) aur sirf admin ki apni company se judta hai | Ek company ka admin platform ke account ya doosri company mein na ghus sake |
| 2026-12-21 | Admin password sirf unka set kar sakta hai jo sirf us company ke hain (na superuser ya staff, na khud, na kisi doosri company mein) | Account hathiyane se bachav; baaki log Change password ya `/admin` se |
| 2026-12-21 | Aakhri active Organization Admin ko demote ya band nahi kiya ja sakta; khud ko demote karne par dashboard par bhej dete hain | Company bina admin ke na reh jaye, aur "Forbidden" page na dikhe |
| 2026-12-21 | Employee ko dashboard par sirf apne tickets ki ginti dikhti hai aur Team table nahi | Privacy; wahi niyam jo ticket list ka hai |
| 2026-12-21 | Company se hataya gaya banda (membership off) delete nahi hota | Purane tickets aur comments bane rahein (PROTECT); login band karne ka option baad mein |
| 2026-12-22 | Graph inline SVG se bante hain, koi chart library, CDN ya bahar ki request nahi | Company ka data apne system se bahar na jaye; koi nayi dependency nahi |
| 2026-12-22 | Dashboard abhi har 15 second mein poll karta hai (WebSocket nahi); asli real-time graphs Phase 4 ke monitoring ke saath | Phase 1 mein simple aur pakka; Channels tab laga denge jab agent ka data aayega |
| 2026-12-22 | Dashboard page aur live JSON ek hi function (`apps/tickets/stats.py`) se ginti lete hain | Page aur refresh ki ginti kabhi alag nahi ho sakti; ek test isi ko pakka karti hai |
| 2026-12-22 | Sample tickets ke description mein `[demo data]` likha hota hai aur `seed_demo --delete` sirf unhi ko hatata hai; koi user ya password nahi banta | Asli tickets surakshit; demo data saaf karna aasan |
| 2026-12-22 | Live JSON mein user ka id bhi jata hai; page kisi aur ka nikle to refresh ruk jata hai aur likha aata hai | Ek browser ke tabs login share karte hain; ek insaan ke page par doosre ki ginti na dikhe |
| 2026-12-22 | Password ka kaam (forgot-password, reset) demo ke baad, aakhir mein | Prince ka faisla: pehle college demo ke liye zaroori cheezein |
| 2026-12-24 | Activity log alag app `apps/audit` mein; record sirf jodte hain. `save()` dobara chalane par error aata hai aur `/admin` mein add / change / delete band hai | Log par bharosa tabhi hota hai jab koi use badal na sake |
| 2026-12-24 | Log mein password, reply ka text aur galat type kiya hua anjaan username kabhi nahi rakhte (anjaan username par sirf "Unknown username" likha jata hai) | Log kabhi kabhi galti se password username ke dabbe mein type kar dete hain; privacy pehle |
| 2026-12-24 | Activity ka IP sirf `REMOTE_ADDR` se; `X-Forwarded-For` par bharosa nahi | Client woh header khud likh sakta hai. Production mein proxy ke peeche sahi IP ke liye trusted-proxy setting alag se aayegi |
| 2026-12-24 | Sign-in, sign-out aur galat sign-in us insaan ki har company ke liye alag likhe jate hain; company-rahit events sirf `/admin` mein dikhte hain | Har company ko sirf apna record dikhe, doosri company ke log ka nahi |
| 2026-12-24 | `/activity/` sirf Organization Admin aur Auditor ke liye (read-only); IT Manager, IT Technician aur Employee ko 403; company na ho to dashboard par bhej dete hain | Log dekhna nigrani ka kaam hai, ticket ka kaam nahi |
| 2026-12-24 | Ticket page ka History card us har insaan ko dikhta hai jo ticket dekh sakta hai (IP nahi); reply history mein nahi aata (woh Conversation mein hai) | Pata chale kisne kab status ya assignee badla, bina kisi ka private data dikhaye |
| 2026-12-24 | Jis company ke activity records hon use delete nahi kar sakte (PROTECT); badalne ki jagah band kar do (`is_active`) | Audit record kabhi gayab na ho |
| 2026-12-24 | README ka license: "All rights reserved" (MIT ya koi open license nahi); repo Private rehta hai jab tak Phase 1 poori na ho | Prince ise baad mein bechna chahta hai; open license se koi bhi copy karke bech sakta hai |
| 2026-12-24 | `seed_demo` sample tickets purane se naye order mein banata hai | Demo mein purani date wale ticket ko chhota ID dikhe, jaise asli office mein |
| 2026-12-26 | Galat password ki ginti aur lock har account par alag; IP par limit abhi nahi | IP sahi tabhi pata chalta hai jab server ke aage Nginx jaisa proxy ho; woh trusted-proxy setting server install guide mein aayegi |
| 2026-12-26 | Locked account ka message batata hai ki account maujood hai aur kitne minute baad khulega | Asli insaan ko pata chale ki kyun nahi khul raha; chhoti privacy ki keemat, soch kar rakhi |
| 2026-12-26 | Auto sign-out default 60 minute (`OPSDESK_IDLE_MINUTES`); 0 se band (jaise monitoring screen jo din bhar khuli rehti hai) | Tab ya app band karne par server ko turant pata nahi chalta; bina activity ke session band karna sabse sahi tarika hai |
| 2026-12-27 | Personal Settings (look, beep, live refresh) har user ke naam par DB mein; beep default band; sidebar aur login se theme buttons hata diye | Pichhle faisle ke hisaab se beep optional aur chhoti customisation insaan khud kare |
| 2026-12-28 | Company ke niyam (sign-out, galat password limit, lock minute, default look) Org Admin `/settings/company/` se badalta hai aur har badlav Activity mein likhi jati hai | Security ke niyam badalna ek important kaam hai, uska record rehna chahiye; chhoti settings DB mein, secrets `.env` mein (D11) |
| 2026-12-28 | Do companies wale insaan par sabse sakht niyam | Ek company ka admin dheel dekar doosri company ka niyam kamzor na kar sake |
| 2026-12-28 | Unlock sirf Org Admin apni company ke logon ko; superuser aur staff ko nahi | Platform ke accounts company ka admin nahi chheda; unhe `/admin` se kholte hain |
| 2026-12-30 | Backup `scripts/` ki jagah Django commands (`apps/backup`), `pg_dump` custom format, koi nayi dependency nahi (`psycopg` pehle se hai) | Settings aur database ka password ek hi jagah se; Windows aur Linux par ek jaisa; D10 ke hisaab se kam technology |
| 2026-12-30 | Har backup ke saath `.json` (SHA-256 aur har table ki row ginti), jo ginti aur dump ek hi snapshot se leta hai | Backup lete waqt log kaam karte rahein to bhi ginti sahi mile; badli ya adhuri file pakdi jaye |
| 2026-12-30 | `restore_check` backup ko temporary database (`<naam>_restore_check`) mein restore karke ginti milata hai aur use hata deta hai; asli database ko haath nahi | Jo backup restore nahi hua, woh backup nahi (D9) |
| 2026-12-30 | `backups/` Git se ignore; sirf `opsdesk-<date>-<time>.dump` naam ki files hi purani hone par hatayi jaati hain (default 14 rakhte hain) | Backup mein company ka poora data aur password hash hote hain; apni doosri files kabhi delete na hon |
| 2026-12-30 | CI mein asli secret nahi: har run mein `secrets.token_urlsafe` se nakli `SECRET_KEY` aur DB password banta hai (log mein mask), aur container ka PostgreSQL `trust` login par, jo sirf run ke andar dikhta hai | Repo mein koi password ya key kabhi nahi, chahe repo public ho |
| 2026-12-30 | Test ke liye tez (kamzor) password hasher sirf `config/settings/ci.py` mein; base, dev, prod mein `PASSWORD_HASHERS` ko chhoona mana hai, aur 3 tests yeh pakke karte hain | Poori suite 362 se 60 second par aayi, bina asli server ki security kamzor kiye |
| 2026-12-30 | CI mein `OPSDESK_REQUIRE_PG_TOOLS=1`: `pg_dump` na mile to backup ke asli tests fail honge, skip nahi | CI chupchaap bina backup test chalaye green na ho |
