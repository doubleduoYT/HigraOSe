import unittest

from messages import Inbox


class MessagesTests(unittest.TestCase):
    def test_compose_and_stable_id_after_delete(self):
        inbox = Inbox(frozenset({"local-a", "local-b"}))
        self.assertIsNone(inbox.send("draft", 0))
        self.assertTrue(inbox.open("local-a"))
        self.assertIsNone(inbox.send("  ", 1))
        first = inbox.send("Hello", 2)
        self.assertTrue(inbox.delete(first))
        self.assertGreater(inbox.send("Again", 3), first)

    def test_read_and_delete_are_conversation_scoped(self):
        inbox = Inbox(frozenset({"local-a", "local-b"}))
        system = inbox.add("local-a", "system", "Ready", 4)
        other = inbox.add("local-b", "peer", "Hi", 5)
        self.assertEqual(inbox.unread("local-a"), 1)
        self.assertTrue(inbox.open("local-a"))
        self.assertEqual(inbox.unread("local-a"), 0)
        self.assertEqual(inbox.unread("local-b"), 1)
        self.assertFalse(inbox.delete(other))
        self.assertTrue(inbox.delete(system))
        self.assertEqual(inbox.items[0].timestamp, 5)


    def test_close_retention_and_exact_delete(self):
        inbox = Inbox()
        inbox.open("sim-info")
        inbox.close()
        self.assertIsNone(inbox.send("draft", 1))
        for time in range(65):
            self.assertIsNotNone(inbox.add("sim-info", "peer", "same\r\nline", time))
        self.assertEqual(inbox.unread("sim-info"), 60)
        self.assertEqual(inbox.items[0].text, "same\nline")
        self.assertEqual(inbox.items[0].id, 6)
        inbox.open("sim-info")
        self.assertEqual(inbox.unread("sim-info"), 0)
        self.assertTrue(inbox.delete(10))
        self.assertEqual(len(inbox.items), 59)
        self.assertIsNone(inbox.send("😀" * 121, 0))
