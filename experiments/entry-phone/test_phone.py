import unittest

from phone import Phone


class PhoneTests(unittest.TestCase):
    def test_local_dial_connect_and_hang_up(self):
        phone = Phone({"sim": "001"})
        for key in "001":
            phone.digit(key)
        self.assertTrue(phone.dial())
        self.assertFalse(phone.ring("sim", incoming=True))
        self.assertTrue(phone.answer(10))
        self.assertEqual(phone.elapsed(25), 15)
        self.assertTrue(phone.end(25))
        self.assertFalse(phone.end(25))
        self.assertEqual(phone.history, [("sim", "outgoing", "ended", 15)])

    def test_incoming_accept_then_decline_next(self):
        phone = Phone({"sim": "001"})
        self.assertTrue(phone.ring("sim", incoming=True))
        self.assertTrue(phone.ringtone)
        self.assertTrue(phone.answer(0))
        self.assertFalse(phone.ringtone)
        self.assertTrue(phone.end(6))
        self.assertTrue(phone.ring("sim", incoming=True))
        self.assertTrue(phone.end(10))
        self.assertEqual(phone.history[-1], ("sim", "incoming", "declined", 0))

    def test_unknown_contact_has_no_side_effect(self):
        phone = Phone({"sim": "001"})
        phone.digit("9")
        self.assertFalse(phone.dial())
        self.assertFalse(phone.ring("unknown", incoming=True))
        self.assertEqual(phone.history, [])
