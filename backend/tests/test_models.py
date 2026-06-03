"""Data-model tests: the full Phase 0 entity graph persists and relates."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.models import (
    Action,
    AlarmDefinition,
    AlarmEvent,
    AuditLog,
    Page,
    PageVersion,
    PlcConnection,
    Project,
    ProjectMembership,
    Tag,
    TagValue,
    User,
)
from app.models.enums import (
    ActionType,
    AlarmSeverity,
    DataType,
    DriverType,
    EditSource,
    Role,
    ScalingType,
    TagAccess,
    TagSource,
)


async def test_full_entity_graph(db_session):
    user = User(email="eng@example.com", password_hash=hash_password("supersecret123"))
    db_session.add(user)
    await db_session.flush()

    project = Project(name="Impianto", owner_id=user.id)
    db_session.add(project)
    await db_session.flush()

    membership = ProjectMembership(
        user_id=user.id, project_id=project.id, role=Role.admin
    )
    db_session.add(membership)

    conn = PlcConnection(
        project_id=project.id,
        name="PLC1",
        driver_type=DriverType.simulation,
        config_json={"scan_interval_ms": 500, "tags": {}},
        poll_interval_ms=1000,
    )
    db_session.add(conn)
    await db_session.flush()

    tag = Tag(
        project_id=project.id,
        plc_connection_id=conn.id,
        name="livello_vasca",
        address="DB10.DBD0",
        data_type=DataType.real,
        access=TagAccess.read,
        source=TagSource.plc,
        scaling_type=ScalingType.linear,
        scaling_json={
            "type": "linear",
            "raw_min": 0,
            "raw_max": 27648,
            "eu_min": 0,
            "eu_max": 100,
            "clamp": True,
        },
        unit="%",
        deadband=0.5,
    )
    db_session.add(tag)
    await db_session.flush()

    page = Page(project_id=project.id, name="Panoramica", layout_json={"objects": []})
    db_session.add(page)
    await db_session.flush()

    db_session.add(
        PageVersion(
            page_id=page.id,
            version=1,
            layout_json={"objects": []},
            author_id=user.id,
            source=EditSource.manual,
        )
    )

    action = Action(
        page_id=page.id,
        trigger="button_click:start_btn",
        action_type=ActionType.set_bit,
        target_tag_id=tag.id,
        value="true",
        required_role=Role.operator,
    )
    db_session.add(action)

    alarm_def = AlarmDefinition(
        project_id=project.id,
        tag_id=tag.id,
        condition="{livello_vasca} > 90",
        severity=AlarmSeverity.alarm,
        message="Vasca alta",
    )
    db_session.add(alarm_def)
    await db_session.flush()

    db_session.add(
        AlarmEvent(
            alarm_definition_id=alarm_def.id,
            project_id=project.id,
            raised_at=datetime.now(timezone.utc),
            value_at_raise=92.0,
        )
    )

    db_session.add(
        AuditLog(
            user_id=user.id,
            project_id=project.id,
            action_type="write_tag",
            tag_id=tag.id,
            old_value="false",
            new_value="true",
            source=EditSource.manual,
        )
    )

    db_session.add(
        TagValue(
            time=datetime.now(timezone.utc),
            tag_id=tag.id,
            value_numeric=73.2,
            quality="good",
        )
    )

    await db_session.commit()

    # Reload and assert relationships.
    loaded = await db_session.get(Project, project.id)
    assert loaded is not None
    assert loaded.owner_id == user.id

    tags = (
        await db_session.execute(select(Tag).where(Tag.project_id == project.id))
    ).scalars().all()
    assert len(tags) == 1
    assert tags[0].scaling_json["raw_max"] == 27648

    events = (
        await db_session.execute(
            select(AlarmEvent).where(AlarmEvent.project_id == project.id)
        )
    ).scalars().all()
    assert len(events) == 1
    assert events[0].cleared_at is None  # still active


async def test_membership_unique_per_user_project(db_session):
    import pytest
    from sqlalchemy.exc import IntegrityError

    user = User(email="u2@example.com", password_hash="x")
    db_session.add(user)
    await db_session.flush()
    project = Project(name="P", owner_id=user.id)
    db_session.add(project)
    await db_session.flush()

    db_session.add(ProjectMembership(user_id=user.id, project_id=project.id, role=Role.editor))
    await db_session.flush()
    db_session.add(ProjectMembership(user_id=user.id, project_id=project.id, role=Role.viewer))
    with pytest.raises(IntegrityError):
        await db_session.flush()
