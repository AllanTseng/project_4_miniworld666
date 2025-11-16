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
