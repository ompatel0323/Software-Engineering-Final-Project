# Online Restaurant Ordering System API

## Local MySQL setup

Run the shell commands below from `FinalProject/`.

1. Use Python 3.10 or newer to create a virtual environment and install the project dependencies, including `python-dotenv`.

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

2. Start MySQL and connect with `mysql -u root -p`. Create the database in the MySQL prompt.

   ```sql
   CREATE DATABASE restaurant_api;
   ```

3. Copy the example configuration and set `DB_PASSWORD` in `.env` to your MySQL password. Change the other `DB_*` values if your installation uses different settings.

   ```sh
   cp .env.example .env
   ```

4. Create the tables and load the demo data.

   ```sh
   python seed_data.py
   ```

   The seed command skips loading if menu categories already exist. For a disposable demo database, `python seed_data.py --reset` deletes all rows in the nine restaurant tables and reloads the sample data.

5. Start the API. It also creates any missing tables during startup.

   ```sh
   uvicorn api.main:app --reload
   ```

6. Open the interactive API documentation at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

## Demo requests

- `GET /ingredients/alerts` shows low-stock ingredients. Adding order items reserves recipe ingredients, and removing an order item releases its reservation.
- `GET /promo-codes/validate/SAVE10` and `GET /promo-codes/validate/WELCOME5` show active discounts. `GET /promo-codes/validate/EXPIRED20` returns an expired-code error.
- `GET /reviews/?is_complaint=true` lists complaints. `GET /reviews/dishes/summary` shows dish ratings and complaint counts.
- Revenue reports include only `paid` payments and group them by the order creation date in UTC. The seed includes paid orders on the day it runs and in the previous month. Use those dates for daily and date-range reports and the corresponding year for monthly reports.

## Tests

From `FinalProject/`, activate the virtual environment in each new terminal before running the suite. `python -m pytest` uses the same Python that has the project dependencies installed.

```sh
source .venv/bin/activate
python -m pytest -v
```
