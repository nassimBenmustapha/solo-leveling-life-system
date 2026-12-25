# SYSTEM // Solo Leveling Life & Finance Tracker (Django MVC)

A modern Django MVC (MVT) web application inspired by the **Solo Leveling System** for tracking life objectives (quests, XP, levels, ranks) and personal finances (income, expenses, balance), complete with authentication and a holographic dark-mode dashboard.

## Features
- **Hunter Authentication**: Login & Player Awakening (Registration) pages.
- **Level & XP System**: Completing quests awards XP based on difficulty (`E-Rank` to `S-Rank`) and automatically levels up your Hunter Profile (`E` → `D` → `C` → `B` → `A` → `S`).
- **Quest Log (Life Objectives)**: Create, filter, complete, and drop quests across categories (`Strength`, `Intelligence`, `Agility`, `Vitality`, `Finance`, `Daily`).
- **Treasury (Money Tracking)**: Track income and expenses, view net balance, and manage transaction history.
- **Hunter Status Dashboard**: Unified overview of your level, XP progress bar, rank, active quests, and recent transactions.

## Setup & Run
1. Create and activate a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Run database migrations:
   ```powershell
   python manage.py makemigrations
   python manage.py migrate
   ```
4. Start the development server:
   ```powershell
   python manage.py runserver
   ```
5. Open `http://127.0.0.1:8000/` in your browser.
