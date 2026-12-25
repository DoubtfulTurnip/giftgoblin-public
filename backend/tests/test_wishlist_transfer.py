from app.models.wishlist import Item, WishList
from tests.conftest import auth_headers, create_user, create_wishlist


def test_transfer_preserves_gifts_without_claims_or_sharing(client, db_session):
    owner = create_user(db_session, "owner@example.org", "owner")
    guest = create_user(db_session, "guest@example.org", "guest")
    source = create_wishlist(db_session, owner.id)
    db_session.add(Item(wishlist_id=source.id, owner_id=owner.id, title="Coffee", item_type="voucher",
                        price=25, currency="NZD", quantity=2, notes="private", bought_by_name="someone"))
    db_session.commit()
    url = f"/api/lists/{source.id}/export"
    assert client.get(url, headers=auth_headers(guest)).status_code == 404
    response = client.get(url, headers=auth_headers(owner))
    assert response.status_code == 200, response.text
    document = response.json()
    gift = document["items"][0]
    assert "notes" not in gift and "bought_by_name" not in gift
    assert gift["quantity"] == 2 and gift["item_type"] == "voucher"
    copied = client.post("/api/lists/import", headers=auth_headers(guest), json=document)
    assert copied.status_code == 201, copied.text
    new = db_session.get(WishList, copied.json()["id"])
    assert new.owner_id == guest.id and not new.is_public and new.items[0].currency == "NZD"
    document["items"].append({"title": "Invalid", "item_type": "money_goal"})
    assert client.post("/api/lists/import", headers=auth_headers(guest), json=document).status_code == 422
    assert db_session.query(WishList).count() == 2
