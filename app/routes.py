import os

from flask import Blueprint, abort, g, jsonify, request, send_from_directory
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from .extensions import db
from .models import Task, TaskStatus, Team, TeamInvitation, TeamMember, User

bp = Blueprint("api", __name__)


def get_json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "Тело запроса должно быть JSON-объектом")
    return data


def require_str(data, field, max_length=200):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        abort(400, f"Поле '{field}' обязательно и должно быть непустой строкой")
    return value.strip()


def require_int(data, field):
    value = data.get(field)
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        abort(400, f"Поле '{field}' обязательно и должно быть целым числом")
    return value


def get_or_404(model, obj_id, name):
    obj = db.session.get(model, obj_id)
    if obj is None:
        abort(404, f"Не найдено: {name} с id {obj_id}")
    return obj


def check_assignee(team, assignee_id):
    get_or_404(User, assignee_id, "Пользователь")
    if not team.has_member(assignee_id):
        abort(400, "Исполнитель должен быть участником команды")


def require_member(team):
    if not team.has_member(g.user.id):
        abort(403, "Требуется членство в команде")


def require_admin(team):
    require_member(team)
    if team.admin_id != g.user.id:
        abort(403, "Требуются права администратора этой команды")


DOCS_DIR = os.path.join(os.path.dirname(__file__), "docs")


@bp.get("/openapi.yaml")
def openapi_spec():
    return send_from_directory(DOCS_DIR, "openapi.yaml", mimetype="application/yaml")


@bp.get("/docs")
def swagger_ui():
    return send_from_directory(DOCS_DIR, "swagger.html")


@bp.get("/health")
def health():
    db.session.execute(text("SELECT 1"))
    return jsonify(status="ok", db="ok")


@bp.post("/users")
def create_user():
    data = get_json()
    username = require_str(data, "username")
    password = data.get("password")
    if len(username) > 64 or not isinstance(password, str) or not 12 <= len(password) <= 128:
        abort(400, "Имя: до 64 символов; пароль: от 12 до 128 символов")
    user = User(username=username, password_hash=generate_password_hash(password))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(400, "Пользователь с таким именем уже существует")
    return jsonify(user.to_dict()), 201


@bp.get("/users")
def list_users():
    users = db.session.scalars(select(User).order_by(User.id)).all()
    return jsonify([u.to_dict() for u in users])


@bp.post("/teams")
def create_team():
    data = get_json()
    name = require_str(data, "name", 128)
    admin_id = g.user.id

    team = Team(name=name, admin_id=admin_id)
    team.members.append(TeamMember(user_id=admin_id))
    db.session.add(team)
    db.session.commit()
    return jsonify(team.to_dict()), 201


@bp.get("/teams/<int:team_id>")
def get_team(team_id):
    team = get_or_404(Team, team_id, "Команда")
    require_member(team)
    return jsonify(team.to_dict())


@bp.post("/teams/<int:team_id>/members")
def add_member(team_id):
    team = get_or_404(Team, team_id, "Команда")
    require_admin(team)
    user_id = require_int(get_json(), "user_id")
    get_or_404(User, user_id, "Пользователь")
    if team.has_member(user_id):
        abort(400, "Пользователь уже состоит в команде")

    if db.session.get(TeamInvitation, (team_id, user_id)):
        abort(400, "Приглашение уже существует")
    db.session.add(TeamInvitation(team_id=team_id, user_id=user_id))
    db.session.commit()
    return jsonify(team_id=team_id, user_id=user_id), 201


@bp.post("/teams/<int:team_id>/invitations/accept")
def accept_invitation(team_id):
    team = get_or_404(Team, team_id, "Команда")
    invitation = db.session.get(TeamInvitation, (team_id, g.user.id))
    if invitation is None:
        abort(403, "Нет приглашения для текущего пользователя")
    team.members.append(TeamMember(user_id=g.user.id))
    db.session.delete(invitation)
    db.session.commit()
    return jsonify(team.to_dict()), 201


@bp.delete("/teams/<int:team_id>/members/<int:user_id>")
def remove_member(team_id, user_id):
    team = get_or_404(Team, team_id, "Команда")
    require_admin(team)
    if user_id == team.admin_id:
        abort(400, "Нельзя удалить администратора команды")
    member = db.session.get(TeamMember, (team_id, user_id))
    if member is None:
        abort(404, "Участник не найден")
    db.session.execute(update(Task).where(Task.team_id == team_id, Task.assignee_id == user_id).values(assignee_id=None))
    db.session.delete(member)
    db.session.commit()
    return "", 204


@bp.post("/teams/<int:team_id>/tasks")
def create_task(team_id):
    team = get_or_404(Team, team_id, "Команда")
    require_admin(team)
    data = get_json()
    title = require_str(data, "title")
    author_id = g.user.id
    description = data.get("description", "")
    if not isinstance(description, str) or len(description) > 8000:
        abort(400, "Поле 'description' должно быть строкой")
    get_or_404(User, author_id, "Пользователь")

    assignee_id = data.get("assignee_id")
    if assignee_id is not None:
        assignee_id = require_int(data, "assignee_id")
        check_assignee(team, assignee_id)

    task = Task(
        team_id=team.id,
        author_id=author_id,
        assignee_id=assignee_id,
        title=title,
        description=description,
    )
    db.session.add(task)
    db.session.commit()
    return jsonify(task.to_dict()), 201


@bp.get("/teams/<int:team_id>/tasks")
def list_team_tasks(team_id):
    team = get_or_404(Team, team_id, "Команда")
    require_member(team)
    tasks = db.session.scalars(select(Task).where(Task.team_id == team_id).order_by(Task.id)).all()
    return jsonify([t.to_dict() for t in tasks])


@bp.get("/tasks/<int:task_id>")
def get_task(task_id):
    task = get_or_404(Task, task_id, "Задача")
    require_member(task.team)
    return jsonify(task.to_dict())


@bp.delete("/tasks/<int:task_id>")
def delete_task(task_id):
    task = get_or_404(Task, task_id, "Задача")
    require_admin(task.team)
    db.session.delete(task)
    db.session.commit()
    return "", 204


@bp.patch("/tasks/<int:task_id>/assignee")
def set_assignee(task_id):
    task = get_or_404(Task, task_id, "Задача")
    require_admin(task.team)
    assignee_id = require_int(get_json(), "assignee_id")
    check_assignee(task.team, assignee_id)

    task.assignee_id = assignee_id
    db.session.commit()
    return jsonify(task.to_dict())


@bp.patch("/tasks/<int:task_id>/status")
def set_status(task_id):
    task = get_or_404(Task, task_id, "Задача")
    require_member(task.team)
    data = get_json()
    status = require_str(data, "status")

    try:
        new_status = TaskStatus(status)
    except ValueError:
        allowed = ", ".join(s.value for s in TaskStatus)
        abort(400, f"Неизвестный статус. Допустимые: {allowed}")
    if g.user.id not in (task.assignee_id, task.team.admin_id):
        abort(403, "Статус может менять только исполнитель или администратор команды")

    task.status = new_status
    db.session.commit()
    return jsonify(task.to_dict())
