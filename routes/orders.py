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
