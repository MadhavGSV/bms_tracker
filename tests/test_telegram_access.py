import pytest
from unittest.mock import AsyncMock, MagicMock
from config import Config
from telegram_bot import MonitorTelegramBot

def test_config_access_fields(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_ADMIN_CHAT_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    cfg_file = tmp_path / "test_cfg.json"
    cfg = Config()
    cfg.admin_chat_id = "12345"
    cfg.allowed_chat_ids = ["12345", "67890"]
    cfg.pending_requests = {"99999": "@alice"}
    cfg.invite_tokens = {"BMS-TEST1": "user"}
    cfg.save(filepath=cfg_file)

    cfg_loaded = Config.load(filepath=cfg_file)
    assert cfg_loaded.admin_chat_id == "12345"
    assert "67890" in cfg_loaded.allowed_chat_ids
    assert cfg_loaded.pending_requests.get("99999") == "@alice"
    assert "BMS-TEST1" in cfg_loaded.invite_tokens

@pytest.mark.asyncio
async def test_bot_admin_and_access_control(tmp_path):
    cfg_file = tmp_path / "test_bot_cfg.json"
    cfg = Config()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111", "222"]

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    assert handler.is_admin(111) is True
    assert handler.is_admin(222) is False
    assert handler.is_admin(333) is False

    # Check allowed access
    mock_update_admin = MagicMock()
    mock_update_admin.effective_user.id = 111
    assert await handler.check_access(mock_update_admin) is True

    mock_update_member = MagicMock()
    mock_update_member.effective_user.id = 222
    assert await handler.check_access(mock_update_member) is True

    # Check blocked access
    mock_update_blocked = MagicMock()
    mock_update_blocked.effective_user.id = 999
    mock_update_blocked.message.reply_html = AsyncMock()
    assert await handler.check_access(mock_update_blocked) is False
    mock_update_blocked.message.reply_html.assert_called_once()

@pytest.mark.asyncio
async def test_invite_and_join_flow(tmp_path):
    cfg_file = tmp_path / "test_invite_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    # Admin generates invite
    context = MagicMock()
    update_admin = MagicMock()
    update_admin.effective_user.id = 111
    update_admin.message.reply_html = AsyncMock()

    await handler.cmd_invite(update_admin, context)
    assert len(cfg.invite_tokens) == 1
    token = list(cfg.invite_tokens.keys())[0]

    # Non-admin tries to redeem invite
    update_joiner = MagicMock()
    update_joiner.effective_user.id = 555
    update_joiner.effective_user.username = "new_friend"
    update_joiner.message.reply_html = AsyncMock()
    context.args = [token]

    await handler.cmd_join(update_joiner, context)
    assert "555" in cfg.allowed_chat_ids
    assert token not in cfg.invite_tokens  # token consumed

@pytest.mark.asyncio
async def test_admin_bootstrap_on_first_start(tmp_path):
    cfg_file = tmp_path / "test_boot_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = None
    cfg.allowed_chat_ids = []

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 777
    update.effective_user.first_name = "Owner"
    update.message.reply_html = AsyncMock()
    context = MagicMock()

    await handler.cmd_start(update, context)
    assert cfg.admin_chat_id == "777"
    assert "777" in cfg.allowed_chat_ids

@pytest.mark.asyncio
async def test_approval_callback(tmp_path):
    cfg_file = tmp_path / "test_appr_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]
    cfg.pending_requests = {"888": "@guest"}

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    # Admin clicks Approve button
    update_cb = MagicMock()
    update_cb.effective_user.id = 111
    update_cb.callback_query.data = "approve:888"
    update_cb.callback_query.answer = AsyncMock()
    update_cb.callback_query.edit_message_text = AsyncMock()
    context = MagicMock()
    context.bot.send_message = AsyncMock()

    await handler.handle_approval_callback(update_cb, context)
    assert "888" in cfg.allowed_chat_ids
    assert "888" not in cfg.pending_requests
    context.bot.send_message.assert_called_once()

@pytest.mark.asyncio
async def test_cmd_alerts_display(tmp_path):
    cfg_file = tmp_path / "test_alerts_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 111
    update.message.reply_html = AsyncMock()
    context = MagicMock()

    await handler.cmd_alerts(update, context)
    update.message.reply_html.assert_called_once()
    msg = update.message.reply_html.call_args[0][0]
    assert "Booking Open" in msg
    assert "New Theatre Added" in msg
    assert "New Show Added" in msg
    assert "New Date Available" in msg
    assert "Show Timing Rescheduled" in msg
    assert "Show Removed / Cancelled" in msg
    assert "Zero-Spam Guarantee" in msg or "Anti-Spam Guarantee" in msg

@pytest.mark.asyncio
async def test_cmd_interval_view_and_update(tmp_path):
    cfg_file = tmp_path / "test_interval_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]
    cfg.check_interval_seconds = 300

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 111
    update.message.reply_html = AsyncMock()
    context = MagicMock()

    # View interval
    context.args = []
    await handler.cmd_interval(update, context)
    update.message.reply_html.assert_called_once()
    assert "Currently checking BookMyShow every" in update.message.reply_html.call_args[0][0]

    # Update interval
    context.args = ["2"]
    update.message.reply_html.reset_mock()
    await handler.cmd_interval(update, context)
    assert cfg.check_interval_seconds == 120
    update.message.reply_html.assert_called_once()
    assert "2 minute(s)" in update.message.reply_html.call_args[0][0]

@pytest.mark.asyncio
async def test_cmd_feedback_forward_to_admin(tmp_path):
    cfg_file = tmp_path / "test_fb_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111", "999"]

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 999
    update.effective_user.full_name = "Friend"
    update.effective_user.username = "friend_user"
    update.message.reply_html = AsyncMock()
    context = MagicMock()
    context.bot.send_message = AsyncMock()

    # Feedback with text
    context.args = ["AMB", "Dolby", "Atmos", "show", "was", "missing"]
    await handler.cmd_feedback(update, context)

    update.message.reply_html.assert_called_once()
    assert "Feedback Received!" in update.message.reply_html.call_args[0][0]

    # Verify message sent to Admin
    context.bot.send_message.assert_called_once()
    call_kwargs = context.bot.send_message.call_args[1]
    assert call_kwargs["chat_id"] == "111"
    assert "AMB Dolby Atmos show was missing" in call_kwargs["text"]
    assert "friend_user" in call_kwargs["text"]


@pytest.mark.asyncio
async def test_cmd_interval_hard_deck_non_admin(tmp_path):
    cfg_file = tmp_path / "test_hard_deck_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111", "999"]
    cfg.check_interval_seconds = 300
    cfg.min_user_interval_minutes = 5

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 999
    update.effective_user.full_name = "Friend"
    update.effective_user.username = "friend_user"
    update.message.reply_html = AsyncMock()
    context = MagicMock()
    context.bot.send_message = AsyncMock()

    # Non-admin requests interval below hard deck (e.g. 2 minutes)
    context.args = ["2"]
    await handler.cmd_interval(update, context)

    # Verify interval is NOT changed immediately
    assert cfg.check_interval_seconds == 300
    # User gets informed that approval is required
    update.message.reply_html.assert_called_once()
    assert "Administrator Approval Required" in update.message.reply_html.call_args[0][0]

    # Admin receives notification with inline buttons
    context.bot.send_message.assert_called_once()
    call_kwargs = context.bot.send_message.call_args[1]
    assert call_kwargs["chat_id"] == "111"
    assert "High-Frequency Interval Request" in call_kwargs["text"]
    assert "2 minute(s)" in call_kwargs["text"]

    # Non-admin requests interval AT or ABOVE hard deck (e.g. 5 minutes)
    update.message.reply_html.reset_mock()
    context.bot.send_message.reset_mock()
    context.args = ["5"]
    await handler.cmd_interval(update, context)

    assert cfg.check_interval_seconds == 300
    update.message.reply_html.assert_called_once()
    assert "Check interval updated to <b>5 minute(s)</b>" in update.message.reply_html.call_args[0][0]
    # No request sent to admin
    context.bot.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_interval_approval_callback(tmp_path):
    cfg_file = tmp_path / "test_int_cb_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111", "999"]
    cfg.check_interval_seconds = 300

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    # 1. Admin approves the interval request
    update_cb = MagicMock()
    update_cb.effective_user.id = 111
    update_cb.callback_query.data = "appr_int:2:999"
    update_cb.callback_query.answer = AsyncMock()
    update_cb.callback_query.edit_message_text = AsyncMock()
    context = MagicMock()
    context.bot.send_message = AsyncMock()

    await handler.handle_approval_callback(update_cb, context)

    assert cfg.check_interval_seconds == 120
    update_cb.callback_query.edit_message_text.assert_called_once()
    assert "Approved: Check interval updated to 2 minute(s)" in update_cb.callback_query.edit_message_text.call_args[0][0]
    context.bot.send_message.assert_called_once()
    assert context.bot.send_message.call_args[1]["chat_id"] == "999"
    assert "Interval Request Approved" in context.bot.send_message.call_args[1]["text"]

    # 2. Admin rejects an interval request
    update_cb_rej = MagicMock()
    update_cb_rej.effective_user.id = 111
    update_cb_rej.callback_query.data = "rej_int:1:999"
    update_cb_rej.callback_query.answer = AsyncMock()
    update_cb_rej.callback_query.edit_message_text = AsyncMock()
    context.bot.send_message.reset_mock()

    await handler.handle_approval_callback(update_cb_rej, context)

    # Interval remains 120 (not changed to 1 min)
    assert cfg.check_interval_seconds == 120
    update_cb_rej.callback_query.edit_message_text.assert_called_once()
    assert "Rejected: Interval change to 1 minute(s)" in update_cb_rej.callback_query.edit_message_text.call_args[0][0]
    context.bot.send_message.assert_called_once()
    assert context.bot.send_message.call_args[1]["chat_id"] == "999"
    assert "declined by the administrator" in context.bot.send_message.call_args[1]["text"]


@pytest.mark.asyncio
async def test_cmd_city_switch(tmp_path):
    cfg_file = tmp_path / "test_city_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]

    mock_monitor = MagicMock()
    mock_monitor.bms_client = MagicMock()
    mock_monitor.state_manager = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 111
    update.message.reply_html = AsyncMock()
    context = MagicMock()

    # 1. View cities
    context.args = []
    await handler.cmd_city(update, context)
    update.message.reply_html.assert_called_once()
    assert "Current City:" in update.message.reply_html.call_args[0][0]
    assert "Bengaluru" in update.message.reply_html.call_args[0][0]

    # 2. Switch city to Mumbai
    update.message.reply_html.reset_mock()
    context.args = ["mumbai"]
    await handler.cmd_city(update, context)

    assert cfg.city == "mumbai"
    assert cfg.city_code == "MUM"
    assert mock_monitor.bms_client.city == "mumbai"
    assert mock_monitor.bms_client.city_code == "MUM"
    assert mock_monitor.state_manager.is_first_run is True
    update.message.reply_html.assert_called_once()
    assert "Active City Changed to: Mumbai (MUM)" in update.message.reply_html.call_args[0][0]


@pytest.mark.asyncio
async def test_cmd_update(tmp_path, monkeypatch):
    cfg_file = tmp_path / "test_upd_cfg.json"
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111", "222"]

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    # 1. Non-admin calls /update -> rejected
    update_user = MagicMock()
    update_user.effective_user.id = 222
    update_user.message.reply_text = AsyncMock()
    context = MagicMock()

    await handler.cmd_update(update_user, context)
    update_user.message.reply_text.assert_called_once()
    assert "Only the administrator can trigger system updates" in update_user.message.reply_text.call_args[0][0]

    # 2. Admin calls /update -> mock subprocess
    update_admin = MagicMock()
    update_admin.effective_user.id = 111
    mock_status_msg = MagicMock()
    mock_status_msg.edit_text = AsyncMock()
    update_admin.message.reply_html = AsyncMock(return_value=mock_status_msg)

    async def mock_subprocess(*args, **kwargs):
        mock_p = MagicMock()
        mock_p.communicate = AsyncMock(return_value=(b"Already up to date.\n", b""))
        return mock_p

    monkeypatch.setattr("asyncio.create_subprocess_exec", mock_subprocess)

    await handler.cmd_update(update_admin, context)
    update_admin.message.reply_html.assert_called_once()
    mock_status_msg.edit_text.assert_called_once()
    assert "already up to date" in mock_status_msg.edit_text.call_args[0][0]


@pytest.mark.asyncio
async def test_cmd_dates(tmp_path):
    cfg = Config()
    cfg.save = MagicMock()
    cfg.admin_chat_id = "111"
    cfg.monitored_dates = []

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 111
    update.message.reply_html = AsyncMock()
    context = MagicMock()

    # 1. View default (empty) dates
    context.args = []
    await handler.cmd_dates(update, context)
    assert "Auto-tracked" in update.message.reply_html.call_args[0][0]

    # 2. Set specific date
    context.args = ["2026-09-28"]
    await handler.cmd_dates(update, context)
    assert cfg.monitored_dates == ["2026-09-28"]
    assert "2026-09-28" in update.message.reply_html.call_args[0][0]

    # 3. Reset to all
    context.args = ["all"]
    await handler.cmd_dates(update, context)
    assert cfg.monitored_dates == []
    assert "auto-tracking all open dates" in update.message.reply_html.call_args[0][0]


@pytest.mark.asyncio
async def test_cmd_setup_and_city_selection(tmp_path):
    """Tests /setup opens the city selection step and clicking a city updates city and loads movies."""
    cfg = Config()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]
    cfg.city = "hyderabad"
    cfg.save = MagicMock()

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 111
    update.message.reply_html = AsyncMock()
    context = MagicMock()

    # Launch /setup
    await handler.cmd_setup(update, context)
    update.message.reply_html.assert_called_once()
    text = update.message.reply_html.call_args[0][0]
    markup = update.message.reply_html.call_args[1]["reply_markup"]
    assert "Step 1/5: Select Your City" in text
    assert any(btn.text and "Hyderabad" in btn.text for row in markup.inline_keyboard for btn in row)

    # Click city Bengaluru
    update_cb = MagicMock()
    update_cb.effective_user.id = 111
    update_cb.callback_query.data = "wiz:c:bengaluru"
    update_cb.callback_query.answer = AsyncMock()
    update_cb.callback_query.edit_message_text = AsyncMock()

    await handler.handle_callback(update_cb, context)
    assert cfg.city == "bengaluru"
    update_cb.callback_query.edit_message_text.assert_called_once()
    cb_text = update_cb.callback_query.edit_message_text.call_args[0][0]
    assert "Step 2/5: Select Movie" in cb_text
    assert "Bengaluru" in cb_text


@pytest.mark.asyncio
async def test_wizard_movie_and_theatre_selection(tmp_path):
    """Tests selecting a movie and toggling favourite theatres and mode."""
    cfg = Config()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]
    cfg.city = "hyderabad"
    cfg.favourite_theatres = []
    cfg.save = MagicMock()

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    context = MagicMock()
    sess = handler.get_wizard_session(111)

    # 1. Click movie index 0
    update_m = MagicMock()
    update_m.effective_user.id = 111
    update_m.callback_query.data = "wiz:m:0"
    update_m.callback_query.answer = AsyncMock()
    update_m.callback_query.edit_message_text = AsyncMock()

    await handler.handle_callback(update_m, context)
    assert sess["movie"] == sess["movies"][0]["title"]
    m_text = update_m.callback_query.edit_message_text.call_args[0][0]
    assert "Step 3/5: Select Theatres" in m_text

    # 2. Toggle flagship theatre 0
    update_th = MagicMock()
    update_th.effective_user.id = 111
    update_th.callback_query.data = "wiz:th:t:0"
    update_th.callback_query.answer = AsyncMock()
    update_th.callback_query.edit_message_text = AsyncMock()

    await handler.handle_callback(update_th, context)
    assert len(sess["theatres"]) == 1

    # 3. Toggle theatre mode
    update_mode = MagicMock()
    update_mode.effective_user.id = 111
    update_mode.callback_query.data = "wiz:th:mode"
    update_mode.callback_query.answer = AsyncMock()
    update_mode.callback_query.edit_message_text = AsyncMock()

    await handler.handle_callback(update_mode, context)
    assert sess["theatre_mode"] == "all"


@pytest.mark.asyncio
async def test_wizard_format_and_finish_flow(tmp_path):
    """Tests choosing screen formats, dates, and receiving final configuration card."""
    cfg = Config()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]
    cfg.city = "hyderabad"
    cfg.save = MagicMock()

    mock_monitor = MagicMock()
    mock_monitor.state_manager = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    context = MagicMock()
    sess = handler.get_wizard_session(111)
    sess["movie"] = "Resident Evil"
    sess["theatres"] = ["AMB Cinemas: Gachibowli"]

    # 1. Pick format 0
    update_fmt = MagicMock()
    update_fmt.effective_user.id = 111
    update_fmt.callback_query.data = "wiz:fmt:t:0"
    update_fmt.callback_query.answer = AsyncMock()
    update_fmt.callback_query.edit_message_text = AsyncMock()

    await handler.handle_callback(update_fmt, context)
    assert len(sess["formats"]) >= 1

    # 2. Pick date option: all
    update_dt = MagicMock()
    update_dt.effective_user.id = 111
    update_dt.callback_query.data = "wiz:dt:all"
    update_dt.callback_query.answer = AsyncMock()
    update_dt.callback_query.edit_message_text = AsyncMock()

    await handler.handle_callback(update_dt, context)
    assert cfg.movie_title == "Resident Evil"
    assert "AMB Cinemas: Gachibowli" in cfg.favourite_theatres
    assert cfg.save.called
    fin_text = update_dt.callback_query.edit_message_text.call_args[0][0]
    assert "Ticket Alert Configured & Active" in fin_text


@pytest.mark.asyncio
async def test_all_theatres_browser_and_toggle(tmp_path):
    """Tests /all_theatres command, page navigation, and 1-tap theatre addition."""
    cfg = Config()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]
    cfg.city = "hyderabad"
    cfg.favourite_theatres = []
    cfg.save = MagicMock()

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    context = MagicMock()
    update = MagicMock()
    update.effective_user.id = 111
    update.message.reply_html = AsyncMock()

    # 1. Launch /all_theatres
    await handler.cmd_all_theatres(update, context)
    update.message.reply_html.assert_called_once()
    view_text = update.message.reply_html.call_args[0][0]
    assert "All Available Theatres — Hyderabad" in view_text
    assert "Page 1/" in view_text

    # 2. Toggle theatre 0 on page 1
    update_tog = MagicMock()
    update_tog.effective_user.id = 111
    update_tog.callback_query.data = "allth:t:1:0"
    update_tog.callback_query.answer = AsyncMock()
    update_tog.callback_query.edit_message_text = AsyncMock()

    await handler.handle_callback(update_tog, context)
    assert len(cfg.favourite_theatres) == 1
    assert cfg.theatre_mode == "favourites"

    # 3. Navigate to page 2
    update_p2 = MagicMock()
    update_p2.effective_user.id = 111
    update_p2.callback_query.data = "allth:p:2"
    update_p2.callback_query.answer = AsyncMock()
    update_p2.callback_query.edit_message_text = AsyncMock()

    await handler.handle_callback(update_p2, context)
    p2_text = update_p2.callback_query.edit_message_text.call_args[0][0]
    assert "Page 2/" in p2_text


@pytest.mark.asyncio
async def test_interactive_alerts_toggle(tmp_path):
    """Tests 1-tap toggle of notification switches."""
    cfg = Config()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]
    cfg.notify_flags.booking_open = True
    cfg.save = MagicMock()

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    context = MagicMock()
    update_cb = MagicMock()
    update_cb.effective_user.id = 111
    update_cb.callback_query.data = "notif:t:booking_open"
    update_cb.callback_query.answer = AsyncMock()
    update_cb.callback_query.edit_message_text = AsyncMock()

    # Toggle booking_open off
    await handler.handle_callback(update_cb, context)
    assert cfg.notify_flags.booking_open is False
    assert cfg.save.called

    # Toggle booking_open back on
    await handler.handle_callback(update_cb, context)
    assert cfg.notify_flags.booking_open is True


@pytest.mark.asyncio
async def test_start_menu_renders_wizard_buttons(tmp_path):
    """Tests /start for an authorized user presents the 1-tap setup wizard button."""
    cfg = Config()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111", "222"]

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    update = MagicMock()
    update.effective_user.id = 222
    update.effective_user.first_name = "Alex"
    update.message.reply_html = AsyncMock()
    context = MagicMock()

    await handler.cmd_start(update, context)
    update.message.reply_html.assert_called_once()
    markup = update.message.reply_html.call_args[1]["reply_markup"]
    button_labels = [btn.text for row in markup.inline_keyboard for btn in row]
    assert any("Setup Wizard" in label for label in button_labels)
    assert any("All Theatres" in label for label in button_labels)
    assert any("Alert Settings" in label for label in button_labels)


@pytest.mark.asyncio
async def test_text_menu_click_handler(tmp_path):
    """Tests tapping persistent keyboard options or sending text triggers options without typing."""
    cfg = Config()
    cfg.admin_chat_id = "111"
    cfg.allowed_chat_ids = ["111"]
    cfg.city = "hyderabad"

    mock_monitor = MagicMock()
    handler = MonitorTelegramBot(cfg, mock_monitor)

    context = MagicMock()
    update = MagicMock()
    update.effective_user.id = 111
    update.effective_user.first_name = "Rahul"
    update.message.reply_html = AsyncMock()

    # 1. User sends arbitrary text like "hi" or "hello"
    update.message.text = "hi"
    await handler.handle_text_menu_clicks(update, context)
    update.message.reply_html.assert_called_once()
    markup = update.message.reply_html.call_args[1]["reply_markup"]
    btn_texts = [btn.text for row in markup.inline_keyboard for btn in row]
    assert any("Setup Wizard" in b for b in btn_texts)
    assert any("Select Movie" in b for b in btn_texts)
    assert any("All Theatres" in b for b in btn_texts)

    # 2. User taps "🚀 1-Tap Setup Wizard" on bottom keyboard
    update.message.reply_html.reset_mock()
    update.message.text = "🚀 1-Tap Setup Wizard"
    await handler.handle_text_menu_clicks(update, context)
    update.message.reply_html.assert_called_once()
    assert "Step 1/5: Select Your City" in update.message.reply_html.call_args[0][0]







