*APPENDIX 11*

# DEVELOPER GUIDE FOR LOCAL INSTALLATION AND START-UP

Install Git first if needed. Open PowerShell in the directory where you want to keep the project and run the following commands.

~~~powershell
git clone https://github.com/arseniia02/prompt-based-router-configuration-system.git
Set-Location .\prompt-based-router-configuration-system
~~~

Open this folder in Visual Studio Code. If you downloaded a ZIP archive, extract it and open the folder containing `backend`, `frontend` and `databases`. This is the project root used in the startup instructions.

## 9.1. Install Required Tools

Install the required tools before running the project locally. These tools provide the database environment, backend runtime, frontend runtime, version control, and the virtual router platform needed by the prototype.

1.   PostgreSQL and pgAdmin.

2.   Python 3.12 with the Windows Python launcher for the commands below.

3.   Node.js with npm for the frontend.

4.   Git, if cloning the repository.

5.   VirtualBox for the VyOS router VM.

## 9.2. Install and Prepare VyOS

Use VyOS as a virtual router in VirtualBox. This router is the external network device that the application connects to during state collection, configuration deployment, and verification. Download it from the official VyOS site or the rolling/nightly builds page:

~~~text
https://vyos.io/
https://vyos.net/get/nightly-builds/
~~~

6.   Create a 64-bit Linux virtual machine in VirtualBox. Attach a virtual disk and a host-only network adapter.

7.   Attach the VyOS ISO and boot the VM. For a persistent installation, run `install image` in the VyOS console, follow the installer, detach the ISO and restart from the virtual disk.

8.   Use `show interfaces` in the VyOS console to identify the host-only interface by its VirtualBox MAC address. The example uses `eth0`. Substitute the actual interface, such as `eth1` if the first adapter is used for NAT. Use an unused address on the Windows host-only subnet.

9.   Configure the management address and SSH in the VyOS console. Replace `<password>` with a private lab password or omit the password command if the account is already configured.

~~~text
configure
set interfaces ethernet eth0 address '192.168.56.10/24'
set service ssh port '22'
set system login user vyos authentication plaintext-password '<password>'
commit
save
exit
~~~

10.   From Windows PowerShell, test SSH using the configured management address.

~~~powershell
ssh vyos@192.168.56.10
~~~

After confirming that you can log in, run `exit` to return to PowerShell. The password belongs to the VyOS account and can be used for subsequent SSH sessions. Keep it out of PostgreSQL and version control.

## 9.3. Create the PostgreSQL Database

Create the local PostgreSQL database before starting the backend. The backend uses this database to read users, roles, policies, templates, validation rules, router metadata, network state records, deployment results, and audit logs.

11.   Open pgAdmin.

12.   Create database router_automation_db.

13.   Open Query Tool for this database.

14.   For a new, empty database, run the SQL files from `databases/` in this order. Check that each script completes successfully before continuing.

~~~text
001_create_policy_template_tables.sql
002_seed_configuration_templates.sql
003_seed_network_policies.sql
004_create_router_state_tables.sql
005_seed_state_collection_commands.sql
006_seed_intent_verification_requirements.sql
007_create_core_support_tables.sql
008_seed_roles.sql
009_seed_validation_rules.sql
010_create_configuration_request_workflow.sql
~~~

The order is important because some seed files depend on tables and records created earlier. For example, templates, policies, validation rules, and role data must exist before the backend can process configuration requests correctly.

## 9.4. Prepare Project Configuration

Before starting the services, check the local configuration files and environment variables. The backend must know the PostgreSQL connection string and how to resolve router secrets, while the frontend must point API requests to the backend port used by Uvicorn.

- Keep real passwords, router secrets, and private keys outside committed source code.

- Create `backend/.env` for local development. For an OpenAI setup, replace the example values below with your PostgreSQL credentials and API key. URL-encode special characters in the database password.

~~~dotenv
DATABASE_URL=postgresql+psycopg2://postgres:<database_password>@localhost:5432/router_automation_db
AI_PROVIDER=openai
OPENAI_API_KEY=<api_key>
~~~

- For this setup, keep `gpt-5.4-mini` selected in Chat Workspace. The backend supports a local provider, but selecting `gemma` in the current frontend changes only the model name. The frontend still sends the OpenAI provider.

- Make sure the frontend proxy port matches the backend port used in the start command.

> **Local configuration note**
>
> The frontend proxy in frontend/vite.config.js targets http://127.0.0.1:8000. Use port 8000 for Uvicorn.

## 9.5. Start Backend

Open PowerShell in the project root. For the first startup, create the Python virtual environment and install the backend dependencies.

~~~powershell
Set-Location .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

These commands move into the backend folder, create a Python virtual environment, upgrade pip, and install the required backend libraries such as FastAPI, SQLAlchemy, Pydantic, Uvicorn, and Paramiko.

In the same PowerShell window, start the backend on port 8000. For subsequent starts, run this command from the `backend` directory.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
~~~

The --reload option restarts the backend automatically after code changes. With the backend running, open http://127.0.0.1:8000/api/health to check that the API responds. If your local copy already uses a virtual environment named venv, use .\venv\Scripts\python.exe in place of .\.venv\Scripts\python.exe.

## 9.6. Start Frontend

Open a second PowerShell window in the project root while the backend continues running. The frontend provides the browser interface for login, chat-based request submission, router selection, approval, and result review.

~~~powershell
Set-Location .\frontend
npm install
npm run dev
~~~

The `npm install` command downloads the frontend dependencies, and `npm run dev` starts the Vite development server. Open the address printed by Vite. The default is shown below.

~~~text
http://127.0.0.1:5173
~~~

If the page opens but backend data does not load, check that the backend is running and that the proxy port in the frontend configuration matches the backend port.
