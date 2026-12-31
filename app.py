import os
from flask import Flask
from database import DB_PATH, init_db
def create_app(db_path=None, seed_db=False):
    app = Flask(__name__)

    app.config["SECRET_KEY"] = os.environ.get(
        "SECRET_KEY",
        "dev-secret-key-change-before-deployment"
    )

    app.config["DATABASE_PATH"] = db_path or DB_PATH

    init_db(
        app.config["DATABASE_PATH"],
        seed=seed_db
    )

    return app


app = create_app(seed_db=False)