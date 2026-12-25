import re

import pytest

from app.core import email_templates as et
from app.core.groups import wishlists_visible_to
from app.models.wishlist import SharedList, WishList
from tests.conftest import create_user
from tests.santa_helpers import make_group

BASE = "https://gifts.example.com"


def hrefs(html):
    return re.findall(r'href="([^"]+)"', html)


def assert_branded(email, base=BASE):
    assert "<!DOCTYPE html>" in email.html
    assert "GiftGoblin" in email.html
    assert "<" not in email.text
    assert "&#x27;" not in email.text and "&amp;" not in email.text


def test_broken_links_single_wishlist_links_to_it():
    e = et.broken_links_email("Sam", ["A", "B"], 7, BASE)
    assert_branded(e)
    assert f"{BASE}/wishlists/7" in hrefs(e.html)
    assert f"{BASE}/wishlists/7" in e.text


def test_broken_links_multiple_wishlists_links_to_site():
    e = et.broken_links_email("Sam", ["A"], None, BASE)
    assert BASE in hrefs(e.html) or f"{BASE}/" in hrefs(e.html)
    assert "/wishlists/" not in e.html


def test_broken_links_without_base_url_has_no_links():
    e = et.broken_links_email("Sam", ["A"], 7, "")
    assert "href=" not in e.html.split("<body", 1)[1].replace('href=""', "")


def test_digest_links_each_wishlist():
    entries = [
        et.DigestEntry("Ann", 3, "Birthday", 2, 0),
        et.DigestEntry("Bob", 9, "Xmas", 0, 1),
    ]
    e = et.digest_email("Sam", entries, BASE)
    links = hrefs(e.html)
    assert f"{BASE}/wishlists/3" in links and f"{BASE}/wishlists/9" in links
    assert "Ann" in e.text and "Bob" in e.text


def test_birthday_links_site_and_each_wishlist():
    e = et.birthday_email("Ann", 0, [(3, "Birthday"), (4, "Xmas")], BASE)
    links = hrefs(e.html)
    assert f"{BASE}/wishlists/3" in links and f"{BASE}/wishlists/4" in links
    assert BASE in links or f"{BASE}/" in links
    e2 = et.birthday_email("Ann", 5, [], BASE)
    assert "/wishlists/" not in e2.html


def test_price_drop_has_store_and_giftgoblin_links():
    e = et.price_drop_email("Sam", "Lamp", 100.0, 80.0, "$", "https://shop.example/lamp", 3, 11, BASE)
    links = hrefs(e.html)
    assert "https://shop.example/lamp" in links
    assert f"{BASE}/wishlists/3?item=11" in links
    assert f"{BASE}/wishlists/3?item=11" in e.text


def test_price_drop_escapes_title():
    e = et.price_drop_email("Sam", "<script>x</script>", 10.0, 5.0, "$", None, 3, 11, BASE)
    assert "<script>" not in e.html


def test_reserved_items_link_each_item():
    rows = [et.ReservedRow("Lamp", "Ann", "Xmas", 3, 11, "1 Nov"), et.ReservedRow("Mug", "Bob", "B'day", 4, 12, "2 Nov")]
    e = et.reserved_items_email("Sam", rows, BASE)
    links = hrefs(e.html)
    assert f"{BASE}/wishlists/3?item=11" in links and f"{BASE}/wishlists/4?item=12" in links
    assert "Bob" in e.text


def test_group_invite_is_clean_html_and_subject_unescaped():
    e = et.group_invite_email("alex", "sam", "Alex's Family", BASE)
    assert_branded(e)
    assert "Alex's Family" in e.subject and "&#" not in e.subject
    assert "&#x27;" in e.html or "Alex's Family" in e.html
    assert "&lt;h2&gt;" not in e.html
    assert f"{BASE}/settings" in hrefs(e.html)


def test_group_invite_escapes_hostile_names():
    e = et.group_invite_email("<i>x</i>", "<b>y</b>", "<u>z</u>", BASE)
    for tag in ("<i>x", "<b>y", "<u>z"):
        assert tag not in e.html


def test_bug_status_email_is_branded_and_escaped():
    e = et.bug_status_email("Sam", "Bug", "resolved", "<b>boom</b>", "<i>fixed</i>", BASE, "Bug update")
    assert "<!DOCTYPE html>" in e.html and "GiftGoblin" in e.html
    assert "<b>boom</b>" not in e.html and "<i>fixed</i>" not in e.html


def test_test_email_describes_how_it_was_triggered():
    e = et.test_email("smtp.example.com", 587, "from@example.com", "to@example.com", BASE)
    assert "smtp.example.com" in e.text and "Send test email" in e.text
    assert len(e.text.splitlines()) > 1
    assert_branded(e)


def test_simple_email_button_only_when_url_given():
    with_btn = et.simple_email("S", "T", ["para"], BASE, "Open", f"{BASE}/x")
    without = et.simple_email("S", "T", ["para"], BASE)
    assert f"{BASE}/x" in hrefs(with_btn.html) and f"{BASE}/x" in with_btn.text
    assert f"{BASE}/x" not in without.html
    assert_branded(with_btn)
    assert_branded(without)


def test_urls_tolerate_trailing_slash():
    assert et.wishlist_url(BASE + "/", 5) == f"{BASE}/wishlists/5"
    assert et.item_url(BASE + "/", 5, 6) == f"{BASE}/wishlists/5?item=6"
    assert et.wishlist_url("", 5) in (None, "")


def _wl(db, owner, name, public=False):
    w = WishList(name=name, owner_id=owner.id, is_public=public)
    db.add(w)
    db.commit()
    db.refresh(w)
    return w


def test_wishlists_visible_to_rules(db_session):
    owner = create_user(db_session, "o@example.com", "owner")
    member = create_user(db_session, "m@example.com", "member")
    stranger = create_user(db_session, "s@example.com", "stranger")
    shared_only = create_user(db_session, "x@example.com", "sharedonly")
    private = _wl(db_session, owner, "B private")
    public = _wl(db_session, owner, "A public", public=True)
    shared = _wl(db_session, owner, "C shared")
    make_group(db_session, owner, [member])
    db_session.add(SharedList(wishlist_id=shared.id, user_id=stranger.id, permission_level="viewer"))
    db_session.add(SharedList(wishlist_id=shared.id, user_id=member.id, permission_level="viewer"))
    db_session.commit()

    names = lambda viewer: [w.name for w in wishlists_visible_to(db_session, owner.id, viewer.id)]
    assert names(owner) == ["A public", "B private", "C shared"]
    assert names(member) == ["A public", "C shared"]
    assert names(stranger) == ["C shared"]
    assert names(shared_only) == []


def test_broken_links_email_explains_why_and_how_to_fix():
    links = [et.BrokenLink("Lamp", "page_missing", 4), et.BrokenLink("Mug", "site_gone", 5)]
    e = et.broken_links_email("Sam", links, 7, BASE)
    assert_branded(e)
    assert "fetch the details" in e.text and "doesn't seem to exist" in e.text
    assert "Wait a little" in e.text and "enter the details yourself" in e.text
    assert "no longer has this page" not in e.text and "once a month" in e.html
    assert f"{BASE}/wishlists/7?item=4" in hrefs(e.html)
    assert "Technical" not in e.text and "404" not in e.text and "DNS" not in e.text
