from .conftest import auth_headers, create_user, create_wishlist


def test_non_owner_cannot_create_item_in_private_wishlist(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    other_user = create_user(db_session, "other@example.com", "other")
    wishlist = create_wishlist(db_session, owner.id)

    response = client.post(
        "/api/items/",
        headers=auth_headers(other_user),
        data={
            "wishlist_id": wishlist.id,
            "title": "Sneaky item",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "You don't have permission to add items to this wishlist"


def test_hidden_profile_full_name_is_not_in_regular_user_directory(client, db_session):
    owner = create_user(db_session, "hidden@example.com", "hidden")
    owner.full_name = "Private Name"
    owner.profile_visible = False
    viewer = create_user(db_session, "viewer@example.com", "viewer")
    admin = create_user(db_session, "admin@example.com", "admin", is_admin=True)
    db_session.commit()
    directory = client.get("/api/users/", headers=auth_headers(viewer)).json()
    assert next(row for row in directory if row["id"] == owner.id)["full_name"] is None
    directory = client.get("/api/users/", headers=auth_headers(admin)).json()
    assert next(row for row in directory if row["id"] == owner.id)["full_name"] == "Private Name"
