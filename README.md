# Agentic AI-Powered Warehouse Intelligence and Space Planning Platform

The platform helps companies decide **where to use warehouse space** and helps warehouse teams decide **how to use the space inside a facility**. It connects site analysis, space requests and proposals with inventory, product placement and supplier replenishment. The setup below runs the three portals on one Windows workstation with a local MySQL database.

[Installation](#installation) · [MySQL setup](#mysql-setup) · [Demo accounts](#demo-accounts) · [Start the application](#start-the-application) · [Testing](#testing) · [Security](#security-considerations)

## User roles

| Portal | Typical workflow |
| --- | --- |
| **Company** | Submit a space or location-planning request, compare candidate sites, review warehouse proposals and track assigned facilities, stock and suppliers. |
| **Warehouse** | Evaluate land and rental costs, respond to company requests, manage stock, request replenishment, confirm receipts and approve product moves. |
| **Supplier** | Maintain a catalog, accept or reject purchase requests, dispatch partial or full quantities and track deliveries. |

## Key features

- **Location planning.** A LangGraph coordinator ranks potential sites using adjustable weights. The defaults are demand (30%), population (25%), road accessibility (20%), cost (15%) and land suitability (10%). Gemini can explain the calculated results. Local summaries are available when the model is unavailable.
- **Demand forecasting.** The demand agent uses order history to estimate units by weekday, product and region. It shows actual and predicted demand and flags insufficient or stale history.
- **Inventory and replenishment.** The inventory agent identifies low stock and supports reorder decisions. Warehouse receipt confirmation adds the units actually received. Stock movements use row locks, reserved-quantity checks and a transaction ledger.
- **Product slotting.** The slotting agent checks dimensions, weight and handling constraints, then compares bin utilization and picking distance on the floor plan. The operator approves the recommendation and confirms the physical move before occupancy changes.
- **Maps and data import.** Users can preview CSV and Excel imports, explore facility and parcel locations, search nearby services and compare driving routes. Live place search and routing require Google Maps configuration.
- **Analytics and authentication.** Role-scoped dashboards and reports show planning results, stock, supplier requests and space utilization. Users can inspect agent execution steps and download CSV or PDF reports. The API also serves the report data as JSON. Registration and sign-in use the selected portal role, and eligible registered users can recover access by email.

## System architecture and technology stack

```mermaid
flowchart LR
    UI["React portals"] -->|"Axios /api/v1 via Vite in development"| API["FastAPI"]
    API -->|"Role and ownership checks"| S["Application services"]
    S -->|"SQLAlchemy / PyMySQL"| DB[("MySQL 8.4")]
    S --> A["Planning, inventory and slotting agents"]
    A -.->|"Optional explanations"| G["Gemini API"]
    UI -.->|"Map and autocomplete"| M["Maps JavaScript API and Places API (New)"]
    S -.->|"Nearby search and routing"| R["Places API (New) and Routes API"]
    API -->|"Password recovery OTP"| N["Node.js / Nodemailer"]
    N -->|"STARTTLS"| E["Gmail SMTP"]
```

The frontend uses React 19, Vite, React Router, Tailwind CSS and Recharts. FastAPI runs on Uvicorn with Pydantic settings and Alembic migrations. The seven agents cover population, demand, accessibility, cost evaluation, coordination, inventory and product slotting. Their analysis uses LangGraph, H3, NumPy and SciPy. LangChain connects the agents to Gemini.

## Repository structure

The tree shows the tracked paths used for setup and development.

```text
Agentic-AI-Warehouse-Intelligence/
├── Backend/
│   ├── app/                   # API, agents, data models and services
│   ├── data_generation/
│   ├── mailer/                # smtp.mjs, package.json and package-lock.json
│   ├── migrations/
│   ├── scripts/
│   │   └── demo_data/         # 19 CSVs for the three-role demonstration
│   ├── tests/
│   │   └── fixtures/          # Three CSVs and one Excel workbook
│   ├── .env.example
│   ├── .python-version
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── uv.lock
├── Frontend/
│   ├── public/
│   ├── src/
│   ├── tests/
│   │   └── fixtures/          # Excel workbook for browser import tests
│   ├── .env.example
│   ├── package.json
│   ├── package-lock.json
│   ├── playwright.config.js
│   └── vite.config.js
├── .gitignore
└── README.md
```

## Prerequisites

| Tool | Local setup |
| --- | --- |
| Git and Windows PowerShell | Run the commands below in PowerShell. Keep `git`, `uv`, `node` and `npm.cmd` on PATH. The backend starts the Node mailer on demand. |
| Python | Use 3.12, the version selected by [the project pin](Backend/.python-version). The manifest requires `>=3.12`. |
| uv | Use a version that reads the committed [lockfile](Backend/uv.lock). The local environment uses 0.13.15. The project does not pin uv. |
| Node.js and npm | The locked Vite and ESLint versions support Node 20.19+ within 20.x, 22.13+ within 22.x, or 24+. Use the bundled npm with lockfile v3 support. Both npm packages have v3 locks and neither pins an npm version. |
| MySQL | Use MySQL Server 8.4 with TCP on `127.0.0.1:3306` and a MySQL client for provisioning. The historical verification used 8.4.9. |
| Browser | Install Google Chrome for the default Playwright browser channel. |

## Installation

Clone into a new directory. The remaining command blocks start at the repository root unless indicated otherwise.

```powershell
git clone https://github.com/Vojjala-Sharath-Chandra-Prasad/Agentic-AI-Warehouse-Intelligence.git
Set-Location Agentic-AI-Warehouse-Intelligence
```

Install the three dependency sets from their lockfiles. The first sync includes the Python development tools. Create private configuration files only where they do not already exist.

```powershell
Push-Location Backend
uv sync --locked
npm.cmd ci --prefix mailer
Pop-Location

Push-Location Frontend
npm.cmd ci
Pop-Location

foreach ($folder in 'Backend', 'Frontend') {
    if (-not (Test-Path "$folder/.env")) {
        Copy-Item "$folder/.env.example" "$folder/.env"
    }
}
foreach ($databaseProfile in 'migration', 'test') {
    $path = "Backend/.env.$databaseProfile"
    if (-not (Test-Path $path)) {
        $prefix = $databaseProfile.ToUpperInvariant() + '_DB_'
        Get-Content Backend/.env.example |
            Where-Object { $_ -match "^# $prefix" } |
            ForEach-Object { $_.Substring(2) } |
            Set-Content -Encoding utf8 $path
    }
}
```

## Environment variables

Use a private editor to fill in the four files. Generate independent database passwords during provisioning. Generate the JWT signing secret with a password manager. Start a fresh backend process after changes and restart Vite after editing its environment.

| File | Settings |
| --- | --- |
| `Backend/.env` | Set `APP_ENV=development`, `API_HOST=127.0.0.1`, `API_PORT=8000` and `API_PREFIX=/api/v1`. Keep the two local Vite origins in `FRONTEND_ORIGINS`. Set `DB_HOST=127.0.0.1`, `DB_PORT=3306`, `DB_NAME=warehouse_intelligence`, `DB_USER=warehouse_app` and the account's `DB_PASSWORD`. Sign-in requires a random `JWT_SECRET_KEY` of at least 32 characters and `JWT_ALGORITHM=HS256`. |
| `Backend/.env.migration` | Set `MIGRATION_DB_HOST=127.0.0.1`, `MIGRATION_DB_PORT=3306`, `MIGRATION_DB_USER=warehouse_migration` and its `MIGRATION_DB_PASSWORD`. Set `MIGRATION_DB_NAME` to the one schema being migrated. |
| `Backend/.env.test` | Set `TEST_DB_HOST=127.0.0.1`, `TEST_DB_PORT=3306`, `TEST_DB_USER=warehouse_test`, its `TEST_DB_PASSWORD` and the isolated `TEST_DB_NAME` created below. The test runners set `WAREHOUSE_TEST_MODE=1` themselves. Leave it unset for normal startup and demo seeding. |
| `Frontend/.env` | Set `VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1`. Browser Maps settings are optional. Every `VITE_*` value used by the client is public in the built application. |

The [backend template](Backend/.env.example) and [frontend template](Frontend/.env.example) contain the defaults. `DEMO_PASSWORD` is needed only for local seeding. `DEMO_COMPANY_EMAIL`, `DEMO_WAREHOUSE_EMAIL` and `DEMO_SUPPLIER_EMAIL` belong to the separate assignment helper. Leave them empty for the six-account demo.

## MySQL setup

Use a running local MySQL 8.4 server. A DBA provisions the accounts once. FastAPI requires table-specific data grants, Alembic uses a separate migration login, and tests require an empty, migrated schema. The application checks the authenticated identity and grants when opening a connection.

### Create the databases and accounts

For a **fresh installation**, run this SQL in a private DBA client. Check that the names are available first. The example test schema uses the suffix `c01`. If you choose another, use 1–40 lowercase hexadecimal characters and substitute the same schema name throughout setup. MySQL returns each generated password once. Capture it privately into the corresponding backend configuration file.

```sql
CREATE DATABASE warehouse_intelligence CHARACTER SET utf8mb4;
CREATE DATABASE warehouse_security_test_c01 CHARACTER SET utf8mb4;

CREATE USER 'warehouse_app'@'127.0.0.1' IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK;
CREATE USER 'warehouse_migration'@'127.0.0.1' IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK;
CREATE USER 'warehouse_test'@'127.0.0.1' IDENTIFIED BY RANDOM PASSWORD ACCOUNT LOCK;
```

On an existing installation, check the revision with `alembic current` using its migration profile. If it is already at `0014`, verify the grants and proceed to demo setup or startup. The following provisioning recipe is for empty schemas and the shipped revisions `0001`–`0014`.

### Apply the table grants and migrate

<details>
<summary>PowerShell helper for generating the exact DBA grant and revoke statements</summary>

Paste this block into one PowerShell session. It prints SQL for the DBA to review and execute. It opens no database connection. The two sets below cover the 44 table names touched during migration and the 42 business tables at head.

```powershell
$migrationRights = @{
    'CREATE, INDEX' = 'agent_execution_steps auth_audit_logs collection_uploads coordinator_runs
        delivery_items inventory_audit_logs logistics_services maps_usage_counters
        optimization_metrics password_reset_tokens population_runs
        product_movement_tasks product_storage_assignments purchase_orders stock_alerts
        stock_movements stock_transactions warehouse_activities'
    'CREATE, INDEX, REFERENCES' = 'agent_runs optimization_runs password_reset_challenges purchase_request_items
        purchase_requests rack_shelves slotting_recommendations storage_bins
        supplier_catalog_items supplier_deliveries warehouse_aisles warehouse_layouts
        warehouse_proposals warehouse_racks warehouse_zones'
    'CREATE, SELECT, INSERT, UPDATE' = 'alembic_version'
    'CREATE, INDEX, ALTER, INSERT' = 'collection_records user_sessions'
    'CREATE, INDEX, ALTER, INSERT, REFERENCES' = 'company_requests inventory products supplier_profiles suppliers users warehouses'
    'CREATE, DROP' = 'warehouse_setup_codes'
}
$dataRights = @{
    'SELECT, INSERT' = 'agent_execution_steps agent_runs collection_uploads inventory_audit_logs
        logistics_services population_runs rack_shelves stock_movements
        stock_transactions supplier_profiles warehouse_aisles warehouse_racks
        warehouse_zones'
    'INSERT' = 'auth_audit_logs'
    'SELECT, INSERT, UPDATE, DELETE' = 'collection_records products storage_bins warehouses'
    'SELECT, INSERT, UPDATE' = 'company_requests coordinator_runs delivery_items inventory maps_usage_counters
        optimization_metrics optimization_runs password_reset_challenges
        password_reset_tokens product_movement_tasks product_storage_assignments
        purchase_request_items purchase_requests slotting_recommendations stock_alerts
        supplier_catalog_items supplier_deliveries suppliers users warehouse_activities
        warehouse_layouts warehouse_proposals'
    'SELECT' = 'purchase_orders'
    'SELECT, INSERT, DELETE, UPDATE (expires_at)' = 'user_sessions'
}

function Show-WarehouseSql($action, $schema, $account, $rights) {
    $recipient = if ($action -eq 'GRANT') { 'TO' } else { 'FROM' }
    foreach ($entry in $rights.GetEnumerator()) {
        foreach ($table in ($entry.Value.Trim() -split '\s+')) {
            "{0} {1} ON ``{2}``.``{3}`` {4} '{5}'@'127.0.0.1';" -f
                $action, $entry.Key, $schema, $table, $recipient, $account
        }
    }
}
```

</details>

1. Expand and run the helper above. In the **same PowerShell session**, generate the temporary forward-migration grants for the application database. Run the resulting SQL as the DBA and unlock the migration login with `ALTER USER 'warehouse_migration'@'127.0.0.1' ACCOUNT UNLOCK;`.

   ```powershell
   $schema = 'warehouse_intelligence'
   Show-WarehouseSql GRANT $schema warehouse_migration $migrationRights
   ```

2. Set `MIGRATION_DB_NAME=warehouse_intelligence` in `Backend/.env.migration`. From the repository root, run Alembic and confirm `0014 (head)` before continuing. If an upgrade fails, inspect the current revision and tables before retrying. MySQL DDL can commit independently.

   ```powershell
   Push-Location Backend
   uv run --no-cache --offline --no-sync alembic upgrade head
   uv run --no-cache --offline --no-sync alembic current
   Pop-Location
   ```

3. In the helper session, print the following SQL and execute it as the DBA. It withdraws the migration window, retains revision-read access and grants the runtime service its table and column permissions.

   ```powershell
   Show-WarehouseSql REVOKE $schema warehouse_migration $migrationRights
   Show-WarehouseSql GRANT $schema warehouse_migration @{ SELECT = 'alembic_version' }
   Show-WarehouseSql GRANT $schema warehouse_app $dataRights
   "ALTER USER 'warehouse_app'@'127.0.0.1' ACCOUNT UNLOCK;"
   ```

4. For testing, set `$schema = 'warehouse_security_test_c01'` in the helper session and `MIGRATION_DB_NAME=warehouse_security_test_c01` in the migration file. Run `Show-WarehouseSql GRANT $schema warehouse_migration $migrationRights` in PowerShell and apply its output as the DBA. Repeat the Alembic commands in step 2. After confirming head, generate and execute the SQL below. The test account needs the runtime data operations plus an audit-log read for assertions, restricted to the test schema.

   ```powershell
   Show-WarehouseSql REVOKE $schema warehouse_migration $migrationRights
   Show-WarehouseSql GRANT $schema warehouse_test $dataRights
   Show-WarehouseSql GRANT $schema warehouse_test @{ SELECT = 'auth_audit_logs' }
   "ALTER USER 'warehouse_test'@'127.0.0.1' ACCOUNT UNLOCK;"
   ```

5. Restore `MIGRATION_DB_NAME=warehouse_intelligence` and set `TEST_DB_NAME=warehouse_security_test_c01` in the test file. As the DBA, review the final grants. Expect only the application revision read for the migration login and table-specific data access on one schema per service. Keep DBA credentials, global grants, active roles, DDL and `GRANT OPTION` out of runtime and test accounts.

   ```sql
   SHOW GRANTS FOR 'warehouse_app'@'127.0.0.1';
   SHOW GRANTS FOR 'warehouse_migration'@'127.0.0.1';
   SHOW GRANTS FOR 'warehouse_test'@'127.0.0.1';
   ```

## Optional integrations

**Gemini explanations.** Put `GEMINI_API_KEY` in `Backend/.env`. `GEMINI_MODEL` selects the model. The coordinator can rank sites and return local explanations with the key blank.

**Google Maps.** Enable billing and **Maps JavaScript API**, **Places API (New)** and **Routes API** in the Google Cloud project. In the Cloud Console, create two keys and apply both an application restriction and API restrictions to each. [Google Maps key restrictions](https://developers.google.com/maps/api-security-best-practices)

| Key and configuration file | Restrictions in Google Cloud |
| --- | --- |
| Browser · `VITE_GOOGLE_MAPS_API_KEY` in `Frontend/.env` | Allow Maps JavaScript API and Places API (New). Restrict websites to the referrers you use, such as `http://127.0.0.1:5173/*`. Add `http://localhost:5173/*` if used. Optional `VITE_GOOGLE_MAPS_MAP_ID` selects a JavaScript map ID for advanced markers. |
| Server · `GOOGLE_MAPS_SERVER_API_KEY` in `Backend/.env` | Allow Places API (New) and Routes API. Restrict requests to the backend's public egress IP. Keep this key out of all frontend modes and bundles. |

Set provider quotas and budget alerts. Backend controls include `GOOGLE_MAPS_ENABLE_PLACES`, `GOOGLE_MAPS_ENABLE_ROUTES`, `GOOGLE_MAPS_RATE_LIMIT_PER_MINUTE`, `GOOGLE_MAPS_DAILY_PLACES_LIMIT` and `GOOGLE_MAPS_DAILY_ROUTES_LIMIT`.

**Gmail recovery mail.** For a sender with 2-Step Verification and app passwords enabled, set the Gmail address in `SMTP_USERNAME` and a dedicated Google app password in `SMTP_PASSWORD` in `Backend/.env`. Use `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587` and `SMTP_USE_TLS=true` for STARTTLS. A blank `SMTP_FROM_EMAIL` uses the sending address. The backend launches the installed Node mailer when needed. [Google app password setup](https://support.google.com/accounts/answer/185833)

## Demo accounts

The [demo data directory](Backend/scripts/demo_data/) contains the 19 CSVs used by the [three-role seed script](Backend/scripts/seed_three_role_demo.py). The script resolves the directory itself and creates six linked identities, two per role, with facilities, requests, proposals, stock and deliveries.

**Fresh demo database.** Use the migrated local application schema before registering ordinary users. The seeder refuses a database containing non-demo accounts. Check `DB_NAME`, set `APP_ENV=development`, keep `DB_HOST` and `API_HOST` on loopback, and leave `WAREHOUSE_TEST_MODE` unset. In private `Backend/.env` set `DEMO_PASSWORD` to a unique temporary password of 8–256 characters containing uppercase, lowercase, a digit and a special character. Run the seed command from the repository root.

```powershell
Push-Location Backend
uv run --no-cache --offline --no-sync python scripts/seed_three_role_demo.py
Pop-Location
```

**Existing demo accounts and password rotation.** Skip seeding if the six accounts already exist. Editing `DEMO_PASSWORD` leaves existing hashes in place. Before sharing access, the owner can rotate all six passwords together in a private interactive terminal.

```powershell
Push-Location Backend
uv run --no-cache --offline --no-sync python scripts/seed_three_role_demo.py --rotate-demo-passwords
Pop-Location
```

Check the target database and type `ROTATE SIX DEMOS` at the confirmation prompt. Enter and confirm a distinct password for each identity in the hidden prompts. Each must satisfy the policy and differ from the previous password and the seed password. Rotation keeps the account IDs and business records, expires old demo sessions and invalidates outstanding recovery credentials. Clear `DEMO_PASSWORD` after rotation. Verify that old sessions are rejected and the new passwords open the expected dashboards. Demo identities use this local rotation procedure for recovery.

**Try the three portals.** In the seed script, look up the first field of the matching `ACCOUNT_EMAILS` entry privately for the actual sign-in email. The CSV email field is a placeholder. Open a separate browser profile for each simultaneous role and sign out when finished.

| Demo identity | Walkthrough |
| --- | --- |
| Company · C01 or C02 | Review a space request, compare proposals and open an assigned warehouse to inspect its inventory. |
| Warehouse · W01 or W02 | Review company requests, compare land costs, inspect stock alerts and review a proposed bin move. |
| Supplier · S01 or S02 | Inspect the catalog, open a purchase request and follow its dispatch and delivery status. Warehouse receipt confirmation completes the stock update. |

To try a file import, sign in as a Warehouse user and open **Land and Rental Cost**. Preview [land_properties_demo.csv](Backend/tests/fixtures/land_properties_demo.csv). On an empty dataset the expected preview is five valid rows and zero errors. Submit the preview to store the records. For a setup without seeded accounts, register a Warehouse user first.

## Start the application

Start MySQL and complete migrations first. FastAPI starts against the configured schema. It does not create tables or seed accounts at startup. Open two PowerShell terminals at the repository root.

**Terminal 1 — FastAPI**

```powershell
Set-Location Backend
uv run --no-cache --offline --no-sync python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — React**

```powershell
Set-Location Frontend
npm.cmd run dev
```

| Local endpoint | Expected result |
| --- | --- |
| [Application](http://127.0.0.1:5173) | Three-role sign-in. Vite proxies development `/api` requests to FastAPI. |
| [API root](http://127.0.0.1:8000/) · [FastAPI docs](http://127.0.0.1:8000/docs) | Service metadata and interactive API reference. |
| [Health check](http://127.0.0.1:8000/api/v1/health) | HTTP 200 and `database_status` of `connected` when MySQL is reachable with the runtime profile. |

## Testing

Use the empty, migrated test schema from [MySQL setup](#mysql-setup) and run the suites sequentially. The runners select `Backend/.env.test`, create synthetic records and roll back their test transactions. Playwright starts its own API on port 8001 and frontend on port 5174. Keep both ports free and install Chrome before the browser run. The browser test server captures recovery codes locally.

```powershell
Push-Location Backend
uv run --no-cache --offline --no-sync python -m pytest -q -p no:cacheprovider
uv run --no-cache --offline --no-sync ruff check --no-cache app scripts migrations tests data_generation
Pop-Location

Push-Location Frontend
npm.cmd run lint
npm.cmd run build
npm.cmd run test:e2e
Pop-Location
```

The backend import tests load `customers_demand_demo.csv`, `land_properties_demo.csv`, `warehouses_demo.csv` and `product-import-example.xlsx` from [Backend/tests/fixtures](Backend/tests/fixtures/). The browser import test reads its own [Frontend/tests/fixtures/product-import-example.xlsx](Frontend/tests/fixtures/product-import-example.xlsx). Both suites resolve these paths automatically.

**Historical verification — 25 December 2026.** The recorded run passed **186 backend tests and 28 Playwright tests (214 total, 0 failed, 0 skipped)**. Ruff, ESLint and the Vite production build also passed. These results predate the fixture relocation. Coverage included local calculations, mocked providers and local mail transport. Live Maps calls, Gemini responses and Gmail inbox delivery require separate verification.

## Security considerations

- **Private settings.** Keep all four private environment files accessible only to the appropriate OS user or service. Share the tracked `.env.example` templates. Check the intended Git contents and built assets for credentials and database exports before release.
- **Accounts and sessions.** Passwords use Argon2id. An HttpOnly, SameSite=Strict cookie carries a signed JWT tied to a revocable MySQL session. Outside development, the cookie requires HTTPS. Sign out to revoke the current session.
- **OTP recovery.** The server stores keyed digests of the OTP and single-use reset token. Defaults include a six-digit code, five-minute expiry, 60-second resend cooldown and five verification attempts. `OTP_LENGTH`, `OTP_EXPIRE_MINUTES`, `OTP_RESEND_COOLDOWN_SECONDS`, `OTP_MAX_ATTEMPTS`, `OTP_MAX_RESENDS_WINDOW` and `OTP_RESEND_WINDOW_MINUTES` control these limits. Successful reset revokes existing sessions. Review session lifetime and per-process rate limits before a public deployment.
- **Outstanding credential findings.** The December verification recorded a server Maps key in an older browser build and six existing local demo accounts sharing an exposed password with 26 active sessions. Replace and retire the exposed key, verify referrer and IP restrictions, and scan the rebuilt frontend. Rotate the affected accounts and verify revocation before sharing the demo. Keep demo services on loopback.
- **Outstanding schema differences.** A historical comparison at revision `0014` reported 68 Alembic operations, including equivalent or renamed indexes, four missing indexes and three integer-type differences. Reaching head confirms migration history only. Review the differences with authorized metadata access before making schema changes.
