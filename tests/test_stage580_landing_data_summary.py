"""The RU landing explains which data is used, filtered and stored."""

import pytest

from landing_page import render_landing_page
from oauth_metadata import DEFAULT_SITE_BASE_URL


def _assert_data_copy(html: str) -> None:
    hero = html.split('<p class="hero-price">', 1)[1].split('class="returning-hint"', 1)[0]
    assert 'href="#faq">Ваши данные</a>' in hero
    assert "не храним архив обычных ответов" in hero
    assert "до трёх суток" in hero

    faq = html.split('id="faq"', 1)[1].split("</section>", 1)[0]
    overview = faq.split('id="data-overview"', 1)[1].split("</ul>", 1)[0]
    for condition in (
        "в пределах выданных прав и выбранного режима",
        "кратко хранит в памяти",
        "технические сведения об аккаунте, подключении и его использовании",
        "Любой, у кого есть ссылка",
        "до трёх суток с момента подготовки файла",
        "пока действует доступ, с которым её выдали",
        "Если очистка выключена, выгрузка может содержать персональные данные.",
        "распознаваемые поля",
        "отдельная фамилия в заметке может остаться",
        "В кабинете отзовите ключ доступа или отключите подключение помощника.",
        "новые запросы и ссылки, выданные через это подключение",
        "Скачанные файлы и полученные ответы останутся у получателя.",
    ):
        assert condition in overview
    assert "Данные клиники — записи, приёмы и платежи — не сохраняются" not in faq
    assert "Персональные данные ему недоступны" not in faq
    assert "Помощник работает только с метками" not in faq
    assert "[client:123:last_name]" in faq


def test_ru_first_screen_and_faq_state_actual_conditions(monkeypatch):
    monkeypatch.setenv("SITE_BASE_URL", DEFAULT_SITE_BASE_URL)
    _assert_data_copy(render_landing_page())


def test_data_copy_guard_rejects_unconditional_masking(monkeypatch):
    monkeypatch.delenv("SITE_BASE_URL", raising=False)
    html = render_landing_page()
    broken = html.replace(
        "Если очистка выключена, выгрузка может содержать персональные данные.",
        "Выгрузка всегда скрывает все персональные данные.",
    )
    assert broken != html
    with pytest.raises(AssertionError):
        _assert_data_copy(broken)


@pytest.mark.parametrize("origin", ["https://drcloudy-mcp.vromanichev.online", "invalid-origin"])
def test_other_or_invalid_site_origin_keeps_existing_landing(monkeypatch, origin):
    monkeypatch.setenv("SITE_BASE_URL", origin)
    html = render_landing_page()
    assert "Для обычных ответов данные клиники не сохраняются." in html
    assert 'id="data-overview"' not in html
