from datetime import datetime, timezone

from app.services.reservation_emails import ExpiringReservation, build_expiry_email, format_when

WHEN = datetime(2026, 11, 27, 2, 0, tzinfo=timezone.utc)


def _res(title="Lego <set> & more", when=WHEN):
    return ExpiringReservation(
        item_title=title, wishlist_name='Matt\'s "list"', owner_name="Matt", wishlist_id=7, expires_at=when
    )


def test_when_uses_the_users_timezone():
    assert format_when(WHEN, "Pacific/Auckland") == "Friday 27 November at 3:00 pm NZDT"
    assert format_when(WHEN) == "Friday 27 November at 2:00 am UTC"
    assert format_when(WHEN, "Not/AZone") == "Friday 27 November at 2:00 am UTC"


def test_single_reservation_email_says_what_happens_and_links_to_the_list():
    subject, text, html = build_expiry_email("Sam", [_res()], "https://gifts.example.com/", "Pacific/Auckland")
    assert subject == "Your reservation for Lego <set> & more ends tomorrow"
    assert "marked as available again" in text
    assert "https://gifts.example.com/wishlists/7" in text
    assert "https://gifts.example.com/wishlists/7" in html
    assert "Friday 27 November at 3:00 pm NZDT" in text and "Friday 27 November at 3:00 pm NZDT" in html


def test_html_escapes_user_supplied_text():
    _, _, html = build_expiry_email("<b>Sam</b>", [_res()], "https://gifts.example.com", None)
    assert "<set>" not in html
    assert "Lego &lt;set&gt; &amp; more" in html
    assert "&lt;b&gt;Sam&lt;/b&gt;" in html
    assert "<b>Sam</b>" not in html


def test_several_reservations_become_one_email():
    subject, text, html = build_expiry_email("Sam", [_res("Lego"), _res("Book")], "https://gifts.example.com", None)
    assert subject == "2 of your reserved gifts become available again tomorrow"
    assert text.count("- ") >= 2 and "Lego" in html and "Book" in html


def test_email_works_without_a_frontend_url():
    _, text, html = build_expiry_email("Sam", [_res("Lego")], "", None)
    assert "http" not in text
    assert "href" not in html
