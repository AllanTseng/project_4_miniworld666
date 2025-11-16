from flask import Flask, render_template, flash
from dotenv import load_dotenv
import os

# 藍圖
from routes.customers import bp as customers_bp
from routes.orders import bp as orders_bp
from routes.robots import bp as robots_bp
from routes.deliveries import bp as deliveries_bp

from db import query_one, db_ping
import psycopg


def create_app():
    load_dotenv()
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret')

    # 註冊藍圖
    app.register_blueprint(customers_bp)
    app.register_blueprint(orders_bp)``
    app.register_blueprint(robots_bp)
    app.register_blueprint(deliveries_bp)

    @app.get("/healthz")
    def healthz():
        return {"app": "ok"}, 200

    @app.get("/dbz")
    def dbz():
        return ({"db": "ok"}, 200) if db_ping() else ({"db": "down"}, 503)

    @app.get("/")
    def index():
        # 今日儀表統計（若資料庫不可連，顯示 0 並給提示）
        stats = {
            'orders_today': 0,
            'orders_todo': 0,
            'orders_done': 0,
            'revenue_today': 0,
            'deliveries_today': 0,
        }
        sqls = {
            'orders_today': (
                "SELECT COUNT(*) AS c FROM orders WHERE DATE(orders_datetime) = CURRENT_DATE",
                (),
            ),
            'orders_todo': (
                "SELECT COUNT(*) AS c FROM orders WHERE orders_status='1'",
                (),
            ),
            'orders_done': (
                "SELECT COUNT(*) AS c FROM orders WHERE orders_status='2'",
                (),
            ),
            'revenue_today': (
                "SELECT COALESCE(SUM(orders_total_amount),0) AS s FROM orders WHERE DATE(orders_datetime) = CURRENT_DATE",
                (),
            ),
            'deliveries_today': (
                "SELECT COUNT(*) AS c FROM delivery WHERE DATE(delivery_datetime) = CURRENT_DATE",
                (),
            ),
        }
        try:
            for k, (sql, params) in sqls.items():
                row = query_one(sql, params)
                if row:
                    stats[k] = row.get('c', row.get('s', 0))
        except psycopg.OperationalError:
            flash('⚠ 無法連線資料庫（5 秒逾時）。請確認 140.117.68.66:5432 是否可達與帳密正確。', 'error')
        except Exception as e:
            flash(f'⚠ 查詢失敗：{e}', 'error')
        return render_template('index.html', stats=stats)

    return app


if __name__ == "__main__":
    app = create_app()
    app = create_app()
    app.run(debug=True)
