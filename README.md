# BuhnRop Bank

A Windows desktop banking simulator with a Tkinter client, FastAPI backend, and transactional SQLite storage. The ledger, virtual cards, and ATM use simulated PHP. In provider mode, account opening uses the Didit sandbox API and deposits use PayMongo test checkout.

## Set up on Windows

Install Python 3.11 or newer with Tcl/Tk support. Open PowerShell in the project folder and run these commands using the Windows Python launcher.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1
```

Set the provider environment below in the backend terminal before starting Uvicorn. Leave that terminal open. In a second PowerShell window in the same folder, launch the desktop app.

```powershell
.\.venv\Scripts\python.exe desktop.py
```

If your installation exposes `python` instead of `py`, substitute `python` for the first setup command. FastAPI's interactive API documentation is available at <http://127.0.0.1:8000/docs> while the server is running.

## Connect the provider test environments

Use an authorized PayMongo test workspace and an authorized Didit sandbox application. An adult or organization that owns the workspaces can configure the credentials directly on the backend machine. Keep secrets out of chat and source control.

- **PayMongo.** In the test workspace, obtain a test secret and enable a test checkout method. The app defaults to `card`. Set `PAYMONGO_TEST_METHOD` if your workspace uses another configured test method. If the workspace requires an HTTPS return URL, set `PAYMONGO_RETURN_URL` to your approved page.
- **Didit.** Publish the configured **Basic KYC** workflow in the Sandbox application and obtain a sandbox key with session creation and read permissions. The workflow ID is defined in `providers.py` and goes in each create-session request. Use the provider’s sample data.

After installing the dependencies, the workspace owner can start the provider backend with `./start-provider-backend.ps1`. It prompts for the Didit sandbox key once and saves it encrypted for the current Windows user. To rotate it, run `./start-provider-backend.ps1 -ReplaceDiditKey`. If your dependencies are installed in another interpreter, pass its path with `-Python`. The launcher inherits optional PayMongo and webhook settings from the calling terminal.

To start Uvicorn manually, set these variables in the same PowerShell session that starts it.

```powershell
$env:PAYMONGO_TEST_SECRET = '<PayMongo test secret>'
$env:DIDIT_API_KEY = '<Didit sandbox key>'
$env:DIDIT_WEBHOOK_SECRET = '<Didit webhook signing secret>'
```

Alternatively, set those values in a local `.env.local` file and run Uvicorn with `--env-file .env.local` after installing the requirements. The file is ignored by Git. Use a newly issued key if a key was shared in a message or attachment.

If your sandbox has a different workflow ID, create `didit-workflow.local.json` in the project folder with `{"workflow_id":"YOUR-PUBLISHED-SANDBOX-WORKFLOW-ID"}`. This is the Workflow ID shown in Didit's Workflows page. The local file is ignored by Git and supplies the workflow for new verification sessions and webhook checks.

For webhook delivery, the workspace owner must expose the FastAPI webhook at an authorized public HTTPS endpoint and subscribe the Didit sandbox destination to `status.updated`. The endpoint is `/api/webhooks/didit`. Enter the destination signing secret on the backend. With a signing secret configured, **Check verification status** reads the stored webhook decision. For a local run without a public endpoint, leave that secret unset and use **Check verification status** to retrieve the decision directly from Didit.

The desktop app opens the verification page in a browser. To build the optional SDK modal on a fresh checkout, run `npm ci` and `npm run build:didit` from the project folder. The page also provides a direct link to the hosted sandbox flow.

The backend accepts test keys only. For a standalone developer check without providers, set `$env:BANK_LOCAL_TEST = '1'` before launching the backend. Remove that variable for provider mode. Existing locally approved users complete Didit verification when they switch to provider mode. Their account records, virtual cards, and transaction history are retained.

## Use the simulator

1. Open an account with a fictional username and password. The account starts pending.
2. Select **Open Didit verification**. Finish the sandbox flow using sample data, then select **Check verification status**. An approved provider decision activates the account. In local testing mode use **Simulate Didit approval**.
3. Select **Deposit** and enter an amount. Complete the provider’s test checkout and check its status in the app. The backend confirms a matching test payment before adding virtual funds.
4. Sign out and create a second account. Approve it and copy its account number.
5. Sign back in as the first user and transfer to the second account. Verify the amount in each account's balance and transaction history.
6. Select **ATM** from the account screen and create a virtual card with a four-digit demo PIN. Copy the virtual card number, sign out, and select **ATM portal** from the sign-in screen.
7. Insert the virtual card by entering its number and enter the PIN. The ATM supports balance inquiry, deposits, transfers, withdrawals, pending deposits, and a mini statement. Withdrawals use PHP 100 increments, up to PHP 20,000 per withdrawal. Select **Eject card** when finished.

The backend creates `demo.sqlite3` next to `server.py` and keeps balances in integer centavos. Transfers and ATM withdrawals commit their balance changes and history entries together. ATM access expires five minutes after PIN entry, and ejecting the card ends the ATM session. Demo endpoints are intended for the local server on loopback.
