### Installing necessary packages:  
* `pip install fastapi`
* `pip install "uvicorn[standard]"`  
* `pip install sqlalchemy`  
* `pip install pymysql`
* `pip install pytest`
* `pip install pytest-mock`
* `pip install httpx`
* `pip install cryptography`
### Run the server:
`uvicorn api.main:app --reload`

The default database is MySQL and can be configured with `DB_HOST`, `DB_NAME`, `DB_PORT`, `DB_USER`, and `DB_PASSWORD`. For local SQLite development, set `DATABASE_URL` to a SQLAlchemy URL such as `sqlite:///./restaurant.db`.

Sales reports include only orders with a `Paid` or `Completed` payment status. Ingredient shortages are recorded for staff review at `GET /resources/shortage-alerts`; acknowledge an alert with `PATCH /resources/shortage-alerts/{alert_id}`. Order-detail creation and quantity changes reserve recipe ingredients, and deleting an order detail releases its reservation.
### Test API by built-in docs:
[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)