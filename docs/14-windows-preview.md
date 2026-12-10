# 14. Local website preview on Windows

Everything runs on your own computer at http://127.0.0.1:8000. No payments, no accounts anywhere else, no external email. **These Windows scripts were written but not run on Windows** (they were checked only as far as the Python commands go, on Linux). If a step fails, send me the message and I will fix it.

## 1. Install the tools (once)
Open **PowerShell** and run:
```powershell
winget install -e --id Python.Python.3.13
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Git.Git
```
Close and reopen PowerShell so the new programs are found.

## 2. Get the code
```powershell
cd $HOME
git clone https://github.com/eliaskanj89-dotcom/quant90-pro.git
cd quant90-pro
```
(The repository is private; Git will ask you to sign in to GitHub the first time.)

## 3. Set up and load data (once, about 10 to 20 minutes)
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\windows\setup.ps1
```
This creates a virtual environment, builds the website, downloads football results from 2018/19 (Football-Data.co.uk), NFL, F1 and other free sources, and adds clearly labelled demo members and demo selections. Downloads come straight from the original sources to your PC. If a source is unreachable it is reported and skipped; nothing is invented.

## 4. Start the site
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\windows\start.ps1
```
Your browser opens at http://127.0.0.1:8000. Stop it with Ctrl+C.

## Demo logins
Open `data\demo_credentials.txt` (created by setup). It lists three accounts: `demo-free`, `demo-vip` and `demo-admin`, each with a random password. Log in at `/login`.
- Free account: public and free member pages; VIP content shows as locked.
- VIP account: market history and forecast explanations.
- Admin account: the admin workspace at `/admin`.

## What to try
- `/` the homepage, then `/plays` (Today's plays, with filters), `/parlays`, `/results` (periods, breakdowns, CSV, archive search), `/membership`, `/account`.
- Log in as free and as VIP to see locked and unlocked plays. Demo entries are labelled DEMO.
- `/admin`: publication queue and lifecycle, data-rights badges, manual-review and dispute queues, settlement corrections, customers, pricing.
- Admin only: `/events`, `/model-record`, `/forecast-archive` (research tools kept out of the customer site).

## Notes
- The preview needs the Football-Data.co.uk site to be reachable from your PC. It is not reachable from my cloud session, which is why I generated the screenshots from a database built earlier.
- Payments stay off. Nothing here can take money.
- To reset everything: delete the `data` folder and run `setup.ps1` again.
