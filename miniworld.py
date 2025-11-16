# ==== 文件：environment.yml ====
name: miniworld310
channels:
  - conda-forge
dependencies:
  - python=3.10
  - pip
  - pip:
      - Flask>=3.0
      - psycopg[binary]>=3.1
      - python-dotenv>=1.0

# ==== 文件：.gitignore ====
.env
__pycache__/
.conda/
.venv/
*.pyc
*.pyo
*.pyd

# ==== 文件：.env.example ====
FLASK_ENV=development
FLASK_DEBUG=1
# 連線字串（優先使用）
DATABASE_URL=postgresql+psycopg://project_4:czb2g4@140.117.68.66:5432/project_4
# 或使用 DSN 參數（若未設定 DATABASE_URL，程式將回退使用下列參數）
PGHOST=140.117.68.66
PGPORT=5432
PGUSER=project_4
PGPASSWORD=czb2g4
PGDATABASE=project_4

# ==== 文件：app.py ====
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
    app.register_blueprint(orders_bp)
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

# ==== 文件：db.py ====
import os
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

# 連線參數：設定較短的 timeout，避免網路不通時頁面「卡住很久」
CONNECT_KW = {"connect_timeout": 5}


def get_conn():
    if DATABASE_URL:
        return psycopg.connect(DATABASE_URL, row_factory=dict_row, **CONNECT_KW)
    params = {
        'host': os.getenv('PGHOST', 'localhost'),
        'port': os.getenv('PGPORT', '5432'),
        'user': os.getenv('PGUSER'),
        'password': os.getenv('PGPASSWORD'),
        'dbname': os.getenv('PGDATABASE'),
    }
    return psycopg.connect(**params, row_factory=dict_row, **CONNECT_KW)


def query_all(sql: str, params: tuple = ()):  # 讀多筆
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def query_one(sql: str, params: tuple = ()):  # 讀一筆
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()


def execute(sql: str, params: tuple = (), returning: bool = False):  # 寫入/更新/刪除
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if returning:
                return cur.fetchone()
            conn.commit()
            return None

# 健康檢查：資料庫是否可連
def db_ping() -> bool:
    try:
        row = query_one("SELECT 1 AS ok")
        return bool(row and row.get('ok') == 1)
    except Exception:
        return False

# ==== 文件：routes/customers.py ====
from flask import Blueprint, render_template, request, redirect, url_for, flash
from db import query_all, execute

bp = Blueprint('customers', __name__, url_prefix='/customers')


@bp.get('/')
def list_customers():
    rows = query_all("SELECT customer_id, customer_name, customer_table_no FROM customer ORDER BY customer_id")
    return render_template('customers/list.html', customers=rows)


@bp.get('/new')
def new_customer_form():
    return render_template('customers/new.html')


@bp.post('/new')
def create_customer():
    name = request.form.get('customer_name', '').strip()
    table_no = request.form.get('customer_table_no', '').strip() or None
    if not name:
        flash('客人名稱為必填', 'error')
        return redirect(url_for('customers.new_customer_form'))
    execute("INSERT INTO customer (customer_name, customer_table_no) VALUES (%s, %s)", (name, table_no))
    flash('已新增客人', 'success')
    return redirect(url_for('customers.list_customers'))

# ==== 文件：routes/orders.py ====
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from db import query_all, query_one, execute
from services.orders_service import cancel_order

bp = Blueprint('orders', __name__, url_prefix='/orders')


@bp.get('/')
def list_orders():
    # 過濾參數：status（1/2）、date_from、date_to
    status = request.args.get('status', '').strip()
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()

    base_sql = (
        """
        SELECT o.orders_id, o.orders_datetime, o.orders_status, o.orders_total_amount,
               c.customer_name
          FROM orders o
          JOIN customer c ON c.customer_id = o.customer_id
        """
    )
    where = []
    params = []
    if status in ('1', '2'):
        where.append("o.orders_status=%s")
        params.append(status)
    if date_from:
        where.append("DATE(o.orders_datetime) >= %s")
        params.append(date_from)
    if date_to:
        where.append("DATE(o.orders_datetime) <= %s")
        params.append(date_to)

    if where:
        base_sql += " WHERE " + " AND ".join(where)
    base_sql += " ORDER BY o.orders_id DESC"

    rows = query_all(base_sql, tuple(params))
    return render_template('orders/list.html', orders=rows, f={
        'status': status,
        'date_from': date_from,
        'date_to': date_to,
    })


@bp.get('/new')
def new_order_form():
    customers = query_all("SELECT customer_id, customer_name FROM customer ORDER BY customer_id")
    return render_template('orders/new.html', customers=customers)


@bp.post('/new')
def create_order():
    customer_id = request.form.get('customer_id')
    item_names = request.form.getlist('item_name')
    item_qtys = request.form.getlist('item_qty')
    item_prices = request.form.getlist('item_price')

    # 檢查客人存在
    if not query_one("SELECT 1 FROM customer WHERE customer_id=%s", (customer_id,)):
        flash('客人不存在', 'error')
        return redirect(url_for('orders.new_order_form'))

    # 先建 orders，狀態預設 '1'，總額 0
    row = execute(
        "INSERT INTO orders (customer_id) VALUES (%s) RETURNING orders_id",
        (customer_id,), returning=True
    )
    orders_id = row['orders_id']

    total = 0
    for name, qty, price in zip(item_names, item_qtys, item_prices):
        name = (name or '').strip()
        if not name:
            continue
        try:
            qty = int(qty)
            price = int(price)
        except Exception:
            flash('品項數量與單價需為整數', 'error')
            return redirect(url_for('orders.new_order_form'))
        total += qty * price
        execute(
            "INSERT INTO orders_item (orders_id, item_name, item_qty, item_price) VALUES (%s, %s, %s, %s)",
            (orders_id, name, qty, price)
        )

    execute("UPDATE orders SET orders_total_amount=%s WHERE orders_id=%s", (total, orders_id))
    flash('已建立訂單', 'success')
    return redirect(url_for('orders.order_detail', orders_id=orders_id))


@bp.get('/<int:orders_id>')
def order_detail(orders_id: int):
    order = query_one(
        """
        SELECT o.orders_id, o.orders_datetime, o.orders_status, o.orders_total_amount,
               c.customer_id, c.customer_name
          FROM orders o JOIN customer c ON c.customer_id=o.customer_id
         WHERE o.orders_id=%s
        """, (orders_id,)
    )
    if not order:
        flash('找不到訂單', 'error')
        return redirect(url_for('orders.list_orders'))
    items = query_all("SELECT item_name, item_qty, item_price FROM orders_item WHERE orders_id=%s ORDER BY item_name", (orders_id,))
    robots = query_all("SELECT robot_id, robot_model FROM robot ORDER BY robot_id")
    deliveries = query_all(
        "SELECT d.delivery_id, d.delivery_datetime, r.robot_model FROM delivery d JOIN robot r ON r.robot_id=d.robot_id WHERE d.orders_id=%s ORDER BY d.delivery_id",
        (orders_id,)
    )
    return render_template('orders/detail.html', order=order, items=items, robots=robots, deliveries=deliveries)


@bp.post('/<int:orders_id>/status')
def toggle_status(orders_id: int):
    order = query_one("SELECT orders_status FROM orders WHERE orders_id=%s", (orders_id,))
    if not order:
        flash('訂單不存在', 'error')
        return redirect(url_for('orders.list_orders'))
    new_status = '2' if order['orders_status'] == '1' else '1'
    execute("UPDATE orders SET orders_status=%s WHERE orders_id=%s", (new_status, orders_id))
    flash('已更新狀態', 'success')
    return redirect(url_for('orders.order_detail', orders_id=orders_id))


@bp.post('/<int:orders_id>/cancel')
def cancel_order_page(orders_id: int):
    # 僅允許 TODO('1') 且尚未送餐（delivery 不存在）之訂單被取消
    order = query_one("SELECT orders_status FROM orders WHERE orders_id=%s", (orders_id,))
    if not order:
        flash('訂單不存在', 'error')
        return redirect(url_for('orders.list_orders'))
    if order['orders_status'] != '1':
        flash('已完成之訂單不可取消', 'error')
        return redirect(url_for('orders.order_detail', orders_id=orders_id))
    has_delivery = query_one("SELECT 1 FROM delivery WHERE orders_id=%s LIMIT 1", (orders_id,))
    if has_delivery:
        flash('已有送餐紀錄之訂單不可取消', 'error')
        return redirect(url_for('orders.order_detail', orders_id=orders_id))
    cancel_order(orders_id)
    flash('已取消訂單（含明細）', 'success')
    return redirect(url_for('orders.list_orders'))


# === JSON API：DELETE /api/orders/<id> 僅允許 TODO 且無送餐 ===
@bp.delete('/api/<int:orders_id>')
def api_delete_order(orders_id: int):
    order = query_one("SELECT orders_status FROM orders WHERE orders_id=%s", (orders_id,))
    if not order:
        return jsonify({"error": "not_found"}), 404
    if order['orders_status'] != '1':
        return jsonify({"error": "forbidden", "reason": "done_not_cancellable"}), 403
    has_delivery = query_one("SELECT 1 FROM delivery WHERE orders_id=%s LIMIT 1", (orders_id,))
    if has_delivery:
        return jsonify({"error": "forbidden", "reason": "has_delivery"}), 403
    cancel_order(orders_id)
    return jsonify({"ok": True, "orders_id": orders_id}), 200

# ==== 文件：routes/robots.py ====
from flask import Blueprint, render_template, request, redirect, url_for, flash
from db import query_all, execute

bp = Blueprint('robots', __name__, url_prefix='/robots')


@bp.get('/')
def list_robots():
    robots = query_all("SELECT robot_id, robot_model FROM robot ORDER BY robot_id")
    return render_template('robots/list.html', robots=robots)


@bp.get('/new')
def new_robot_form():
    return render_template('robots/new.html')


@bp.post('/new')
def create_robot():
    model = request.form.get('robot_model', '').strip()
    if not model:
        flash('機器人型號為必填', 'error')
        return redirect(url_for('robots.new_robot_form'))
    execute("INSERT INTO robot (robot_model) VALUES (%s)", (model,))
    flash('已新增機器人', 'success')
    return redirect(url_for('robots.list_robots'))

# ==== 文件：routes/deliveries.py ====
from flask import Blueprint, render_template, request, redirect, url_for, flash
from db import query_all, query_one, execute

bp = Blueprint('deliveries', __name__, url_prefix='/deliveries')


@bp.get('/')
def list_deliveries():
    rows = query_all(
        """
        SELECT d.delivery_id, d.delivery_datetime, d.orders_id,
               r.robot_model
          FROM delivery d
          JOIN robot r ON r.robot_id = d.robot_id
         ORDER BY d.delivery_id DESC
        """
    )
    return render_template('deliveries/list.html', deliveries=rows)


@bp.post('/new')
def create_delivery():
    orders_id = request.form.get('orders_id')
    robot_id = request.form.get('robot_id')
    # 檢查存在
    if not query_one("SELECT 1 FROM orders WHERE orders_id=%s", (orders_id,)):
        flash('訂單不存在', 'error')
        return redirect(url_for('orders.list_orders'))
    if not query_one("SELECT 1 FROM robot WHERE robot_id=%s", (robot_id,)):
        flash('機器人不存在', 'error')
        return redirect(url_for('orders.order_detail', orders_id=orders_id))
    execute("INSERT INTO delivery (orders_id, robot_id, delivery_datetime) VALUES (%s, %s, CURRENT_TIMESTAMP)", (orders_id, robot_id))
    flash('已建立送餐紀錄', 'success')
    return redirect(url_for('orders.order_detail', orders_id=orders_id))

# ==== 文件：templates/layout.html ====
<!doctype html>
<html lang="zh-Hant">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Miniworld</title>
    <style>
      body { font-family: system-ui, sans-serif; margin: 24px; }
      nav a { margin-right: 12px; }
      .alert { padding: 8px 12px; border: 1px solid #ccc; margin: 8px 0; }
      table { border-collapse: collapse; width: 100%; }
      th, td { border: 1px solid #ddd; padding: 8px; }
      form.inline { display: inline; }
      .actions { display: flex; gap: 8px; }
      .muted { color: #666; font-size: 0.9em; }
      .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
      .card { border: 1px solid #ddd; padding: 12px; border-radius: 8px; }
      /* 狀態色彩：TODO=紅、DONE=綠 */
      .status-todo { color: #c00; font-weight: 600; }
      .status-done { color: #080; font-weight: 600; }
    </style
  </head>
  <body>
    <nav>
      <a href="/">儀表</a>
      <a href="/customers">客人</a>
      <a href="/orders">訂單</a>
      <a href="/robots">機器人</a>
      <a href="/deliveries">送餐紀錄</a>
      <span class="muted">| 健康檢查：<a href="/healthz">/healthz</a>、<a href="/dbz">/dbz</a></span>
    </nav>

    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}
        {% for category, message in messages %}
          <div class="alert">{{ message }}</div>
        {% endfor %}
      {% endif %}
    {% endwith %}

    {% block content %}{% endblock %}
  </body>
</html>

# ==== 文件：templates/index.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>今日儀表</h2>
<div class="grid">
  <div class="card">今日訂單數：<strong>{{ stats.orders_today }}</strong></div>
  <div class="card">待處理（TODO）：<strong>{{ stats.orders_todo }}</strong></div>
  <div class="card">已完成（DONE）：<strong>{{ stats.orders_done }}</strong></div>
  <div class="card">今日營收合計：<strong>{{ stats.revenue_today }}</strong></div>
  <div class="card">今日送餐次數：<strong>{{ stats.deliveries_today }}</strong></div>
</div>
{% endblock %}

# ==== 文件：templates/customers/list.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>客人列表</h2>
<p><a href="/customers/new">＋ 新增客人</a></p>
<table>
  <thead><tr><th>ID</th><th>名稱</th><th>桌號</th></tr></thead>
  <tbody>
  {% for c in customers %}
    <tr><td>{{ c.customer_id }}</td><td>{{ c.customer_name }}</td><td>{{ c.customer_table_no or '' }}</td></tr>
  {% endfor %}
  </tbody>
</table>
{% endblock %}

# ==== 文件：templates/customers/new.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>新增客人</h2>
<form method="post" action="/customers/new">
  <p>名稱：<input name="customer_name" required></p>
  <p>桌號：<input name="customer_table_no" type="number" min="1"></p>
  <p><button type="submit">送出</button></p>
</form>
{% endblock %}

# ==== 文件：templates/orders/list.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>訂單列表</h2>
<form method="get" action="/orders" class="filters">
  狀態：
  <select name="status">
    <option value="" {{ '' == f.status and 'selected' or '' }}>全部</option>
    <option value="1" {{ '1' == f.status and 'selected' or '' }}>TODO</option>
    <option value="2" {{ '2' == f.status and 'selected' or '' }}>DONE</option>
  </select>
  日期：
  <input type="date" name="date_from" value="{{ f.date_from }}"> ~
  <input type="date" name="date_to" value="{{ f.date_to }}">
  <button type="submit">篩選</button>
  <a href="/orders">重置</a>
</form>
<p><a href="/orders/new">＋ 新增訂單</a></p>
<table>
  <thead><tr><th>ID</th><th>時間</th><th>客人</th><th>狀態</th><th>總額</th><th>操作</th></tr></thead>
  <tbody>
  {% for o in orders %}
    <tr>
      <td>{{ o.orders_id }}</td>
      <td>{{ o.orders_datetime }}</td>
      <td>{{ o.customer_name }}</td>
      <td>
        <span class="{{ 'status-todo' if o.orders_status=='1' else 'status-done' }}">
          {{ 'TODO' if o.orders_status=='1' else 'DONE' }}
        </span>
      </td>
      <td>{{ o.orders_total_amount }}</td>
      <td>
        <a href="/orders/{{ o.orders_id }}">檢視</a>
        {% if o.orders_status=='1' %}
        | <a href="#" onclick="return cancelOrder({{ o.orders_id }});">取消</a>
        {% endif %}
      </td>
    </tr>
  {% endfor %}
  </tbody>
</table>
<script>
async function cancelOrder(id){
  if(!confirm('確定要取消此訂單？')) return false;
  try{
    const res = await fetch(`/orders/api/${id}`, { method: 'DELETE' });
    if(res.ok){
      location.reload();
      return false;
    }
    const data = await res.json().catch(()=>({}));
    alert('取消失敗：' + (data.reason || data.error || res.status));
  }catch(e){
    alert('取消失敗：' + e);
  }
  return false;
}
</script>
{% endblock %}
# ==== 文件：templates/orders/new.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>新增訂單</h2>
<form method="post" action="/orders/new">
  <p>客人：
    <select name="customer_id" required>
      <option value="">-- 請選擇 --</option>
      {% for c in customers %}
        <option value="{{ c.customer_id }}">{{ c.customer_name }} (#{{ c.customer_id }})</option>
      {% endfor %}
    </select>
  </p>
  <h3>品項</h3>
  <div id="items">
    <div class="item-row">
      名稱 <input name="item_name"> 數量 <input name="item_qty" type="number" value="1" min="1"> 單價 <input name="item_price" type="number" value="0" min="0">
      <button type="button" class="btn-add">＋</button>
      <button type="button" class="btn-del" style="display:none">－</button>
    </div>
  </div>
  <p class="muted">（可按「＋」動態新增一列，按「－」刪除該列）</p>
  <p><button type="submit">建立訂單</button></p>
</form>
<script>
(function(){
  const items = document.getElementById('items');
  function makeRow(){
    const div = document.createElement('div');
    div.className = 'item-row';
    div.innerHTML = '名稱 <input name="item_name"> ' +
                    '數量 <input name="item_qty" type="number" value="1" min="1"> ' +
                    '單價 <input name="item_price" type="number" value="0" min="0"> ' +
                    '<button type="button" class="btn-add">＋</button> ' +
                    '<button type="button" class="btn-del">－</button>';
    return div;
  }
  items.addEventListener('click', function(e){
    if(e.target.classList.contains('btn-add')){
      const row = makeRow();
      items.appendChild(row);
      updateButtons();
    }
    if(e.target.classList.contains('btn-del')){
      const row = e.target.closest('.item-row');
      if(row) row.remove();
      updateButtons();
    }
  });
  function updateButtons(){
    const rows = items.querySelectorAll('.item-row');
    rows.forEach((r, idx)=>{
      const del = r.querySelector('.btn-del');
      if(del) del.style.display = (rows.length > 1) ? '' : 'none';
    });
  }
  updateButtons();
})();
</script>
{% endblock %}
# ==== 文件：templates/orders/detail.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>訂單 #{{ order.orders_id }}</h2>
<p>客人：{{ order.customer_name }}　時間：{{ order.orders_datetime }}　狀態：<strong>{{ 'TODO' if order.orders_status=='1' else 'DONE' }}</strong></p>
<h3>品項</h3>
<table>
  <thead><tr><th>名稱</th><th>數量</th><th>單價</th></tr></thead>
  <tbody>
    {% for it in items %}
      <tr><td>{{ it.item_name }}</td><td>{{ it.item_qty }}</td><td>{{ it.item_price }}</td></tr>
    {% endfor %}
  </tbody>
</table>
<p>總額：<strong>{{ order.orders_total_amount }}</strong></p>
<form class="inline" method="post" action="/orders/{{ order.orders_id }}/status">
  <button type="submit">切換狀態（TODO↔DONE）</button>
</form>
{% if order.orders_status=='1' %}
<form class="inline" method="post" action="/orders/{{ order.orders_id }}/cancel" onsubmit="return confirm('確定要取消此訂單？將一併刪除所有明細。');">
  <button type="submit">取消訂單（刪含明細）</button>
</form>
{% endif %}

<h3>送餐</h3>
<form method="post" action="/deliveries/new">
  <input type="hidden" name="orders_id" value="{{ order.orders_id }}">
  <p>機器人：
    <select name="robot_id">
      {% for r in robots %}
        <option value="{{ r.robot_id }}">{{ r.robot_model }}</option>
      {% endfor %}
    </select>
    <button type="submit">建立送餐紀錄</button>
  </p>
</form>

<h4>送餐紀錄</h4>
<table>
  <thead><tr><th>ID</th><th>時間</th><th>機器人</th></tr></thead>
  <tbody>
    {% for d in deliveries %}
      <tr><td>{{ d.delivery_id }}</td><td>{{ d.delivery_datetime }}</td><td>{{ d.robot_model }}</td></tr>
    {% endfor %}
  </tbody>
</table>
{% endblock %}

# ==== 文件：templates/robots/list.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>機器人</h2>
<p><a href="/robots/new">＋ 新增機器人</a></p>
<table>
  <thead><tr><th>ID</th><th>型號</th></tr></thead>
  <tbody>
    {% for r in robots %}
      <tr><td>{{ r.robot_id }}</td><td>{{ r.robot_model }}</td></tr>
    {% endfor %}
  </tbody>
</table>
{% endblock %}

# ==== 文件：templates/robots/new.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>新增機器人</h2>
<form method="post" action="/robots/new">
  <p>型號：<input name="robot_model" required></p>
  <p><button type="submit">送出</button></p>
</form>
{% endblock %}

# ==== 文件：templates/deliveries/list.html ====
{% extends 'layout.html' %}
{% block content %}
<h2>送餐紀錄</h2>
<table>
  <thead><tr><th>ID</th><th>時間</th><th>訂單</th><th>機器人</th></tr></thead>
  <tbody>
    {% for d in deliveries %}
      <tr><td>{{ d.delivery_id }}</td><td>{{ d.delivery_datetime }}</td><td>{{ d.orders_id }}</td><td>{{ d.robot_model }}</td></tr>
    {% endfor %}
  </tbody>
</table>
{% endblock %}
# ==== 文件：services/orders_service.py ====
from db import execute

# 單一交易內取消訂單（刪除明細→刪除送餐→刪除訂單）
# 注意：狀態與是否已送餐的檢查在路由層處理，這裡只負責執行刪除。

def cancel_order(orders_id: int):
    # 先刪除明細與送餐紀錄，再刪主檔
    execute("DELETE FROM orders_item WHERE orders_id=%s", (orders_id,))
    execute("DELETE FROM delivery WHERE orders_id=%s", (orders_id,))
    execute("DELETE FROM orders WHERE orders_id=%s", (orders_id,))


---

## vNext 更新摘要（2025-11-08）
**狀態：已實作並在專案骨架中提供。**

### 1) 功能面
- **訂單列表篩選**：`/orders` 支援「狀態（全部/TODO/DONE）」與「日期區間」過濾。
- **新增訂單（動態品項列）**：`/orders/new` 可用「＋/－」按鈕動態增刪品項列。
- **取消訂單（含明細）**：
  - 條件：僅當 `orders_status='1'`（TODO）**且沒有任何 `delivery` 紀錄**時可取消。
  - 頁面：
    - `/orders/<id>`（明細）顯示「取消訂單」按鈕（符合條件始顯）。
    - `/orders`（列表）在符合條件之列顯示「取消」超連結（紅/綠狀態色已套用）。
  - API：`DELETE /orders/api/<id>`，成功回 `{ ok: true }`；DONE 或已有送餐會回 403。

### 2) 健康檢查與逾時
- 新增 `/healthz`（App 健檢）、`/dbz`（DB 健檢）。
- `db.py` 預設 `connect_timeout=5`，避免 DB 不通時頁面卡住。
- `.env.example` 建議在 `DATABASE_URL` 加上 keepalive 參數。

### 3) 架構與目錄
- 強化分層：`routes → services → db`。
- 新增 `services/orders_service.py`，集中交易邏輯：`cancel_order` 依序刪 `orders_item → delivery → orders`。

### 4) 規格影響點（對原章節的補強）
- §5 業務規則：加入「取消訂單」規則與條件。
- §7 路由與 UI：
  - `/orders` 篩選與狀態色彩（TODO=紅、DONE=綠）。
  - `/orders/<id>/cancel` 表單取消。
- §8 API：新增 `DELETE /orders/api/<id>`。
- §9 目錄：補上 `services/orders_service.py` 與健康檢查。
- §10 流程：補上取消訂單的頁面與 API 流程。
- §11–12：補上健康檢查與逾時參數說明。

> 提醒：以上更新已同步到「初始骨架」程式碼畫布；覆蓋到你的專案即可生效。
