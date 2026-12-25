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
