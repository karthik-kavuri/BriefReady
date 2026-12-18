"""Scope group messages to their corresponding activity permission."""
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0012_message_visibility"
down_revision = "0012_project_revisions"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    columns = {column["name"] for column in sa.inspect(connection).get_columns("project_messages")}
    if "visibility" not in columns:
        op.add_column(
            "project_messages",
            sa.Column("visibility", sa.String(36), server_default="shared", nullable=False),
        )
    existing = connection.execute(sa.text("""
        SELECT activity.id, activity.project_id, activity.actor_id, activity.actor_name,
               activity.actor_role, activity.description, activity.visibility, activity.created_at
        FROM project_activity AS activity
        JOIN projects ON projects.id = activity.project_id
        WHERE projects.group_name IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM project_messages AS message
              WHERE message.project_id = activity.project_id
                AND message.actor_id = 'project-activity'
                AND message.request_id = activity.id
          )
    """)).mappings().all()
    for event in existing:
        connection.execute(sa.text("""
            INSERT INTO project_messages
                (id, project_id, actor_id, actor_name, actor_role, request_id, body,
                 reply_to_id, visibility, created_at)
            VALUES
                (:id, :project_id, 'project-activity', :actor_name, 'Project update',
                 :request_id, :body, NULL, :visibility, :created_at)
        """), {
            "id": str(uuid4()),
            "project_id": event["project_id"],
            "actor_name": event["actor_name"],
            "request_id": event["id"],
            "body": event["description"],
            "visibility": event["visibility"],
            "created_at": event["created_at"],
        })


def downgrade():
    connection = op.get_bind()
    connection.execute(sa.text("DELETE FROM project_messages WHERE actor_id = 'project-activity'"))
    columns = {column["name"] for column in sa.inspect(connection).get_columns("project_messages")}
    if "visibility" in columns:
        with op.batch_alter_table("project_messages") as batch:
            batch.drop_column("visibility")
