*APPENDIX 11*

# DEVELOPER GUIDE FOR LOCAL INSTALLATION AND START-UP

Before installing and starting the system locally, the developer should download the project source code from the GitHub repository.

clone the repository using Git:

~~~powershell
git clone https://github.com/arseniia02/router-automation-system.git
~~~

After cloning or extracting the folder, the developer should open the project folder in Visual Studio Code and continue with the installation of the required tools and dependencies.

## 9.1. Install Required Tools

Install the required tools before running the project locally. These tools provide the database environment, backend runtime, frontend runtime, version control, and the virtual router platform needed by the prototype.

1.   PostgreSQL and pgAdmin.

2.   Python 3.12 or another compatible Python 3 version.

3.   Node.js for the frontend.

4.   Git, if cloning from repository.

5.   VirtualBox for the VyOS router VM.

## 9.2. Install and Prepare VyOS

Use VyOS as a virtual router in VirtualBox. This router is the external network device that the application connects to during state collection, configuration deployment, and verification. Download it from the official VyOS site or the rolling/nightly builds page:

~~~text
https://vyos.io/
https://vyos.net/get/nightly-builds/
~~~

6.   Create a Linux 64-bit virtual machine in VirtualBox.

7.   Attach the VyOS ISO and boot the VM.

8.   Add a Host-only adapter so Windows can reach the router, for example at 192.168.56.10.

9.   Enable SSH on VyOS and set a password for the vyos user.

10.   Check SSH from Windows PowerShell.

~~~powershell
ssh vyos@192.168.56.10
~~~

The SSH test confirms that Windows can reach the virtual router before the application tries to connect through Paramiko. If this command fails, the backend deployment and router-state collection will also fail.

Example VyOS management configuration:

~~~text
configure
set interfaces ethernet eth0 address '192.168.56.10/24'
set service ssh port '22'
set system login user vyos authentication plaintext-password '<password>'
commit
save
exit
~~~

This configuration assigns a management IP address to the VyOS interface, enables SSH on port 22, and creates a password that can be used only for the local prototype connection test. The password should not be stored directly in PostgreSQL.

## 9.3. Create the PostgreSQL Database

Create the local PostgreSQL database before starting the backend. The backend uses this database to read users, roles, policies, templates, validation rules, router metadata, network state records, deployment results, and audit logs.

11.   Open pgAdmin.

12.   Create database router_automation_db.

13.   Open Query Tool for this database.

14.   Run the SQL files from databases/ in this exact order:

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

- Use environment variables or a local .env file for development-only secrets.

- Make sure the frontend proxy port matches the backend port used in the start command.

> **Local configuration note**
>
> The frontend proxy in frontend/vite.config.js targets http://127.0.0.1:8000. Use port 8000 for Uvicorn.

## 9.5. Start Backend

Start the backend first because the frontend depends on the API endpoints provided by FastAPI. The virtual environment keeps Python packages isolated from the rest of the operating system.

~~~powershell
cd D:\router-automation-system\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

These commands move into the backend folder, create a Python virtual environment, upgrade pip, and install the required backend libraries such as FastAPI, SQLAlchemy, Pydantic, Uvicorn, and Paramiko.

Start the backend on port 8000, matching the proxy in frontend/vite.config.js:

~~~powershell
cd D:\router-automation-system\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
~~~

The --reload option restarts the backend automatically after code changes. With the backend running, open http://127.0.0.1:8000/api/health to check that the API responds. If your local copy already uses a virtual environment named venv, use .\venv\Scripts\python.exe in place of .\.venv\Scripts\python.exe.

## 9.6. Start Frontend

Open a second PowerShell window and start the frontend while the backend continues running. The frontend provides the browser interface for login, chat-based request submission, router selection, approval, and result review.

~~~powershell
cd D:\router-automation-system\frontend
npm install
npm run dev
~~~

The npm install command downloads the frontend dependencies, and npm run dev starts the Vite development server. After it starts, open the local browser address shown below:

Open:

~~~text
http://127.0.0.1:5173
~~~

If the page opens but backend data does not load, check that the backend is running and that the proxy port in the frontend configuration matches the backend port.
