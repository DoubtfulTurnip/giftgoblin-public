from .conftest import auth_headers, create_user, create_wishlist


def test_invite_acceptance_grants_shared_access(client, db_session):
    owner = create_user(db_session, "owner@example.com", "owner")
    recipient = create_user(db_session, "recipient@example.com", "recipient")
    third_user = create_user(db_session, "third@example.com", "third")
    wishlist = create_wishlist(db_session, owner.id)

    create_response = client.post(
        f"/api/lists/{wishlist.id}/invites",
        headers=auth_headers(owner),
        data={"can_edit": "false"},
    )
    assert create_response.status_code == 200
    invite = create_response.json()

    detail_response = client.get(
        f"/api/lists/invites/{invite['token']}",
        headers=auth_headers(recipient),
    )
    assert detail_response.status_code == 200
    assert detail_response.json()["wishlist_name"] == wishlist.name

    accept_response = client.post(
        f"/api/lists/invites/{invite['token']}/accept",
        headers=auth_headers(recipient),
    )
    assert accept_response.status_code == 200
    assert accept_response.json()["wishlist_id"] == wishlist.id

    wishlist_response = client.get(
        f"/api/lists/{wishlist.id}",
        headers=auth_headers(recipient),
    )
    assert wishlist_response.status_code == 200
    assert wishlist_response.json()["owner"] == owner.username

    second_accept_response = client.post(
        f"/api/lists/invites/{invite['token']}/accept",
        headers=auth_headers(third_user),
    )
    assert second_accept_response.status_code == 410


def test_revoked_invite_cannot_be_used(client, db_session):
    owner = create_user(db_session, "owner2@example.com", "owner2")
    recipient = create_user(db_session, "recipient2@example.com", "recipient2")
    wishlist = create_wishlist(db_session, owner.id, name="Holiday Wishlist")

    create_response = client.post(
        f"/api/lists/{wishlist.id}/invites",
        headers=auth_headers(owner),
        data={"can_edit": "true"},
    )
    invite = create_response.json()

    revoke_response = client.delete(
        f"/api/lists/{wishlist.id}/invites/{invite['id']}",
        headers=auth_headers(owner),
    )
    assert revoke_response.status_code == 200

    detail_response = client.get(
        f"/api/lists/invites/{invite['token']}",
        headers=auth_headers(recipient),
    )
    assert detail_response.status_code == 410
