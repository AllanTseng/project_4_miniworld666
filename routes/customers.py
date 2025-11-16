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