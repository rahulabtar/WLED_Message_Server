"""Scheduler regression tests. No requests reach a real WLED device."""
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo
import requests
import app


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.object(app, 'DB_FILE', str(Path(self.tmp.name) / 'messages.db'))
        self.db.start()
        app.init_database()
        self.clock = 0

    def tearDown(self):
        self.db.stop()
        self.tmp.cleanup()

    def add(self, count=0, due=0, submitted=0):
        with app.database_connection() as conn:
            return conn.execute('INSERT INTO messages(name,message,color,submitted_at,next_replay,display_count) VALUES (?,?,?,?,?,?)',
                                ('Rahul', 'Test', '#ff0000', submitted, due, count)).lastrowid

    def row(self, id):
        with app.database_connection() as conn:
            conn.row_factory = sqlite3.Row
            return dict(conn.execute('SELECT * FROM messages WHERE id=?', (id,)).fetchone())

    def test_all_weekly_boundaries(self):
        for day in range(19, 26):  # Monday through Sunday, October 2026
            date = datetime(2026, 10, day, tzinfo=ZoneInfo(app.TIMEZONE))
            start, end = app.WAKING_HOURS[date.weekday()]
            for minute, expected in ((start-1, False), (start, True), (end-1, True), (end, False)):
                with self.subTest(day=day, minute=minute):
                    value = date.replace(hour=minute//60, minute=minute%60)
                    self.assertEqual(app.waking_now(value.timestamp()), expected)

    def test_daylight_saving(self):
        for month, day in ((3, 8), (11, 1)):
            for hour, expected in ((6, False), (7, True), (21, False)):
                value = datetime(2026, month, day, hour, tzinfo=ZoneInfo(app.TIMEZONE))
                self.assertEqual(app.waking_now(value.timestamp()), expected)

    def test_validation(self):
        app.validate_config()
        with patch.object(app, 'PLAYLIST_PRESET', 0), self.assertRaises(ValueError):
            app.validate_config()
        with patch.object(app, 'WAKING_HOURS', {}), self.assertRaises(ValueError):
            app.validate_config()

    def test_migrates_existing_database_without_losing_records(self):
        with app.database_connection() as conn:
            conn.execute('DROP TABLE messages')
            conn.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY, name TEXT, message TEXT, color TEXT, submitted_at REAL, next_replay REAL NOT NULL)')
            conn.execute("INSERT INTO messages VALUES (1,'Old','Hello','#ffffff',0,9999999999)")
        app.init_database()
        app.init_database()
        self.assertEqual(app.pending_message(True)['id'], 1)
        self.assertEqual(self.row(1)['display_count'], 0)

    def test_four_displays_and_persistent_delay(self):
        id = self.add()
        with patch.object(app.time, 'time', return_value=100), patch.object(app.random, 'uniform', return_value=12000) as delay:
            for _ in range(5):
                app.record_display(id)
        row = self.row(id)
        self.assertEqual(row['display_count'], 4)
        self.assertEqual(row['last_displayed_at'], 100)
        self.assertEqual(row['next_replay'], 100)
        self.assertEqual(delay.call_count, 3)
        delay.assert_called_with(app.REPLAY_MIN, app.REPLAY_MAX)
        self.assertIsNone(app.pending_message())

    def test_first_display_priority_and_due_order(self):
        repeat = self.add(1, due=1)
        first = self.add(submitted=10)
        self.add(1, due=5)
        with patch.object(app.time, 'time', return_value=100):
            self.assertEqual(app.pending_message()['id'], first)
            app.record_display(first)
            self.assertEqual(app.pending_message()['id'], repeat)

    def test_sleep_applied_once_and_on_reconnect(self):
        scheduler = app.PlaybackScheduler()
        with patch.object(app, 'get_wled_state'), patch.object(app, 'waking_now', return_value=False), patch.object(app, 'load_preset') as load:
            scheduler.step()
            scheduler.step()
            load.assert_called_once_with(46)
            scheduler.connected = False
            scheduler.step()
            self.assertEqual(load.call_count, 2)

    def test_playlist_grace_new_message_and_overdue_repeat(self):
        repeat = self.add(1)
        scheduler = app.PlaybackScheduler()
        played = []
        def play(message):
            played.append(message['id'])
            app.record_display(message['id'])
        with patch.object(app, 'get_wled_state'), patch.object(app, 'waking_now', return_value=True), patch.object(app, 'load_preset') as load, patch.object(app, 'play_queued_message', side_effect=play), patch.object(app.time, 'monotonic', side_effect=lambda: self.clock):
            scheduler.step()
            self.clock = 299
            scheduler.step()
            self.assertEqual(played, [])
            new = self.add()
            scheduler.step()
            self.assertEqual(played, [new])
            self.assertEqual(scheduler.grace_until, 599)
            self.clock = 599
            scheduler.step()
            self.assertEqual(played, [new, repeat])
            self.assertEqual(load.call_args.args, (2,))

    def test_drains_first_displays_before_playlist(self):
        first, second = self.add(), self.add()
        scheduler = app.PlaybackScheduler()
        with patch.object(app, 'get_wled_state'), patch.object(app, 'waking_now', return_value=True), patch.object(app, 'load_preset') as load, patch.object(app, 'play_queued_message', side_effect=lambda m: app.record_display(m['id'])):
            scheduler.step()
            load.assert_not_called()
            scheduler.step()
            load.assert_called_once_with(2)
        self.assertEqual(self.row(first)['display_count'], 1)
        self.assertEqual(self.row(second)['display_count'], 1)

    def test_playback_completes_only_after_full_interval(self):
        id = self.add()
        def sleep(seconds):
            self.clock += seconds
        with patch.object(app, 'waking_now', return_value=True), patch.object(app, 'get_wled_state') as get, patch.object(app, 'display_message'), patch.object(app.time, 'monotonic', side_effect=lambda: self.clock), patch.object(app.time, 'sleep', side_effect=sleep):
            app.play_queued_message(self.row(id))
        self.assertEqual(self.clock, 30)
        self.assertEqual(get.call_count, 31)
        get.assert_called_with(timeout=1)
        self.assertEqual(self.row(id)['display_count'], 1)

    def test_disconnect_or_display_failure_does_not_consume(self):
        for failing in ('display_message', 'get_wled_state'):
            id = self.add()
            with patch.object(app, 'waking_now', return_value=True), patch.object(app, 'display_message'), patch.object(app, 'get_wled_state'), patch.object(app, failing, side_effect=requests.Timeout), self.assertRaises(requests.Timeout):
                app.play_queued_message(self.row(id))
            self.assertEqual(self.row(id)['display_count'], 0)

    def test_sleep_interrupt_does_not_consume(self):
        id = self.add()
        with patch.object(app, 'waking_now', side_effect=[True, False]), patch.object(app, 'display_message'), self.assertRaises(app.QuietHours):
            app.play_queued_message(self.row(id))
        self.assertEqual(self.row(id)['display_count'], 0)
        scheduler = app.PlaybackScheduler()
        with patch.object(scheduler, 'step', side_effect=app.QuietHours), patch.object(app, 'load_preset') as load:
            scheduler.tick()
            load.assert_called_once_with(46)

    def test_failure_resets_connection_and_restart_keeps_pending(self):
        id = self.add()
        scheduler = app.PlaybackScheduler()
        scheduler.connected = True
        with patch.object(app, 'get_wled_state', side_effect=requests.Timeout), patch.object(app.app.logger, 'exception'):
            scheduler.tick()
        self.assertFalse(scheduler.connected)
        app.init_database()
        self.assertEqual(app.pending_message(True)['id'], id)

    def test_sleep_and_wake_transitions(self):
        scheduler = app.PlaybackScheduler()
        with patch.object(app, 'get_wled_state'), patch.object(app, 'waking_now', side_effect=[True, False, False, True]), patch.object(app, 'load_preset') as load:
            for _ in range(4):
                scheduler.step()
        self.assertEqual([call.args[0] for call in load.call_args_list], [2, 46, 2])

    def test_playlist_verification_and_timeout(self):
        response = Mock()
        with patch.object(app.requests, 'post', return_value=response) as post, patch.object(app, 'waking_now', return_value=True), patch.object(app.time, 'sleep'), patch.object(app, 'get_wled_state', side_effect=[{'pl': -1}, {'pl': 2}]):
            app.load_preset(2)
            self.assertEqual(post.call_args.kwargs['json'], {'on': True, 'ps': 2})
        with patch.object(app.requests, 'post'), patch.object(app, 'waking_now', return_value=True), patch.object(app.time, 'sleep'), patch.object(app, 'get_wled_state', return_value={'pl': -1}), self.assertRaises(RuntimeError):
            app.load_preset(2)

    def test_direct_and_wrapped_state(self):
        for data in ({'pl': 2}, {'state': {'pl': 2}}):
            response = Mock()
            response.json.return_value = data
            with patch.object(app.requests, 'get', return_value=response):
                self.assertEqual(app.get_wled_state(), {'pl': 2})

    def test_routes_and_capacity_excludes_completed(self):
        client = app.app.test_client()
        data = {'name': 'Test', 'message': 'Hello', 'color': '#ff0000'}
        result = client.post('/ledmessageboard', data=data)
        self.assertEqual(result.status_code, 303)
        self.assertEqual(client.get(result.headers['Location']).status_code, 200)
        with patch.object(app, 'MAX_QUEUE_SIZE', 1):
            self.assertEqual(client.post('/ledmessageboard', data=data).status_code, 429)
            with app.database_connection() as conn:
                conn.execute('UPDATE messages SET display_count=4')
            data['message'] = 'Another message'
            self.assertEqual(client.post('/ledmessageboard', data=data).status_code, 303)
        self.assertEqual(client.get('/sent/1').status_code, 404)
        self.assertEqual(client.get('/sent/9999').status_code, 404)

    def test_private_confirmation_links(self):
        client = app.app.test_client()
        data = {'name': 'Test', 'message': 'Private example', 'color': '#ff0000'}
        first = client.post('/ledmessageboard', data=data).headers['Location']
        data['message'] = 'Second example'
        second = client.post('/ledmessageboard', data=data).headers['Location']
        self.assertNotEqual(first, second)
        self.assertEqual(len(first.rsplit('/', 1)[1]), 43)
        app.init_database()
        response = client.get(first)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Private example', response.data)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.headers['Referrer-Policy'], 'no-referrer')
        self.assertEqual(client.get('/sent/' + 'x' * 43).status_code, 404)

    def test_spam_checks_and_persistence(self):
        client = app.app.test_client()
        data = {'name': 'Test', 'message': 'Hello', 'color': '#ff0000'}
        self.assertEqual(client.post('/ledmessageboard', data={**data, 'website': 'bot'}).status_code, 400)
        self.assertEqual(client.post('/ledmessageboard', data=data).status_code, 303)
        self.assertEqual(client.post('/ledmessageboard', data=data).status_code, 429)
        for text in ('Two', 'Three'):
            self.assertEqual(client.post('/ledmessageboard', data={**data, 'message': text}).status_code, 303)
        app.init_database()
        self.assertEqual(client.post('/ledmessageboard', data={**data, 'message': 'Four'}, headers={'CF-Connecting-IP': '203.0.113.4'}).status_code, 429)
        with app.database_connection() as conn:
            self.assertNotEqual(conn.execute('SELECT visitor FROM submissions LIMIT 1').fetchone()[0], '127.0.0.1')
            conn.execute('UPDATE submissions SET submitted_at=submitted_at-3601')
        self.assertEqual(client.post('/ledmessageboard', data={**data, 'message': 'Four'}).status_code, 303)

    def test_trusted_proxy_and_hour_limit(self):
        client = app.app.test_client()
        data = {'name': 'Test', 'message': 'Hello', 'color': '#ff0000'}
        with patch.object(app, 'TRUST_CLOUDFLARE', True), patch.object(app, 'RATE_HOUR', 1):
            self.assertEqual(client.post('/ledmessageboard', data=data).status_code, 400)
            self.assertEqual(client.post('/ledmessageboard', data=data, headers={'CF-Connecting-IP': '203.0.113.4'}).status_code, 303)
            data['message'] = 'Other'
            self.assertEqual(client.post('/ledmessageboard', data=data, headers={'CF-Connecting-IP': '203.0.113.4'}).status_code, 429)
            self.assertEqual(client.post('/ledmessageboard', data=data, headers={'CF-Connecting-IP': '203.0.113.5'}).status_code, 303)


if __name__ == '__main__':
    unittest.main()
