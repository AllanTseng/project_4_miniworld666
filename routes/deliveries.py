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