import secrets

import sqlalchemy as sa


def _table(conn, name):
    return sa.Table(name, sa.MetaData(), autoload_with=conn)


def _display_name(full_name, username):
    return ((full_name or "").strip() or username or "").strip() or "Guest"


def backfill_participants(conn: sa.engine.Connection) -> None:
    events = _table(conn, "secret_santa_events")
    parts = _table(conn, "secret_santa_participants")
    assignments = _table(conn, "secret_santa_assignments")
    exclusions = _table(conn, "secret_santa_exclusions")
    opt_outs = _table(conn, "secret_santa_opt_outs")
    members = _table(conn, "group_members")
    users = _table(conn, "users")

    for ev in conn.execute(sa.select(events.c.id, events.c.group_id, events.c.join_token)).all():
        if not ev.join_token:
            conn.execute(
                events.update().where(events.c.id == ev.id).values(join_token=secrets.token_urlsafe(24))
            )

        existing = conn.execute(
            sa.select(parts.c.user_id, parts.c.name_key).where(parts.c.event_id == ev.id)
        ).all()
        by_user = {r.user_id: True for r in existing if r.user_id is not None}
        used_keys = {r.name_key for r in existing}

        opted = {
            r.user_id
            for r in conn.execute(sa.select(opt_outs.c.user_id).where(opt_outs.c.event_id == ev.id))
        }

        wanted = [
            r.user_id
            for r in conn.execute(
                sa.select(members.c.user_id).where(members.c.group_id == ev.group_id).order_by(members.c.id)
            )
        ]
        for col_pairs in (
            [(assignments, "giver_id"), (assignments, "receiver_id")],
            [(exclusions, "user_a_id"), (exclusions, "user_b_id")],
        ):
            for tbl, col in col_pairs:
                for r in conn.execute(
                    sa.select(tbl.c[col]).where(tbl.c.event_id == ev.id, tbl.c[col].isnot(None)).order_by(tbl.c.id)
                ):
                    if r[0] not in wanted:
                        wanted.append(r[0])

        for uid in wanted:
            if uid in by_user:
                continue
            u = conn.execute(
                sa.select(users.c.full_name, users.c.username).where(users.c.id == uid)
            ).first()
            if u is None:
                continue
            name = _display_name(u.full_name, u.username)
            base = name.lower()
            key, n = base, 1
            while key in used_keys:
                n += 1
                key = f"{base} {n}"
            used_keys.add(key)
            conn.execute(
                parts.insert().values(
                    event_id=ev.id,
                    user_id=uid,
                    source="member",
                    display_name=name if n == 1 else f"{name} {n}",
                    name_key=key,
                    email_nudges=True,
                    pin_failed=0,
                    status="opted_out" if uid in opted else "in",
                )
            )
            by_user[uid] = True

        pid = {
            r.user_id: r.id
            for r in conn.execute(
                sa.select(parts.c.id, parts.c.user_id).where(
                    parts.c.event_id == ev.id, parts.c.user_id.isnot(None)
                )
            )
        }
        for uid, participant_id in pid.items():
            for tbl, user_col, part_col in (
                (assignments, "giver_id", "giver_participant_id"),
                (assignments, "receiver_id", "receiver_participant_id"),
                (exclusions, "user_a_id", "participant_a_id"),
                (exclusions, "user_b_id", "participant_b_id"),
            ):
                conn.execute(
                    tbl.update()
                    .where(
                        tbl.c.event_id == ev.id,
                        tbl.c[user_col] == uid,
                        tbl.c[part_col].is_(None),
                    )
                    .values({part_col: participant_id})
                )


def link_participants_by_email(conn: sa.engine.Connection) -> int:
    parts = _table(conn, "secret_santa_participants")
    users = _table(conn, "users")

    by_email: dict[str, list] = {}
    for r in conn.execute(sa.select(users.c.id, users.c.email, users.c.is_active)):
        key = (r.email or "").strip().lower()
        if key and r.is_active:
            by_email.setdefault(key, []).append(r)

    taken = {
        (r.event_id, r.user_id)
        for r in conn.execute(
            sa.select(parts.c.event_id, parts.c.user_id).where(parts.c.user_id.isnot(None))
        )
    }
    rows = conn.execute(
        sa.select(parts.c.id, parts.c.event_id, parts.c.email)
        .where(parts.c.user_id.is_(None), parts.c.status != "removed", parts.c.email.isnot(None))
        .order_by(parts.c.id)
    ).all()

    linked = 0
    for r in rows:
        matches = by_email.get((r.email or "").strip().lower(), [])
        if len(matches) != 1:
            continue
        uid = matches[0].id
        if (r.event_id, uid) in taken:
            continue
        conn.execute(parts.update().where(parts.c.id == r.id).values(user_id=uid))
        taken.add((r.event_id, uid))
        linked += 1
    return linked
